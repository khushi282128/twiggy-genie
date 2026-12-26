import argparse
import csv
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

from eval_scoring import score_case


ROOT = Path(__file__).resolve().parent
PILOT_IDS = (1, 3, 4)
FULL_IDS = tuple(range(1, 26))


def write_results(path, run):
    temporary = path / "results.tmp"
    temporary.write_text(json.dumps(run, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path / "results.json")
    with (path / "results.csv").open("w", encoding="utf-8", newline="") as output:
        fields = ["id", "status", "violations", "incomplete", "mcp_calls", "model_invocations", "gemini_requests", "input_tokens", "output_tokens", "latency_seconds", "estimated_cost_usd"]
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for case in run["cases"]:
            writer.writerow({key: "; ".join(case.get(key, [])) if key in {"violations", "incomplete"} else case.get(key) for key in fields})


def chat(client, token, conversation_id, text):
    payload = {"conversation_id": conversation_id, "turn_id": str(uuid4()), "message": text, "evaluation": True}
    events = []
    event_type = "message"
    data = []
    with client.stream("POST", "/api/chat", json=payload, headers={"Authorization": f"Bearer {token}"}) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line:
                if data:
                    events.append((event_type, json.loads("\n".join(data))))
                event_type, data = "message", []
            elif line.startswith("event:"):
                event_type = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].lstrip())
    if not any(name == "done" for name, _ in events):
        raise RuntimeError("incomplete stream")
    return events


def cart(client, token):
    response = client.get("/api/cart", headers={"Authorization": f"Bearer {token}"})
    response.raise_for_status()
    return response.json()


def catalogue_options(telemetry):
    options = []
    for entry in telemetry.get("catalogue", []):
        result = entry.get("result", {})
        if entry.get("tool") == "search_restaurants":
            for restaurant in result.get("results", []):
                options.extend((restaurant.get("name", ""), dish) for dish in restaurant.get("dishes", []))
        elif entry.get("tool") == "get_menu":
            options.extend((result.get("name", ""), dish) for dish in result.get("dishes", []))
    return options


def run_case(client, intent, checkpoint):
    started = time.monotonic()
    token = None
    observations = []
    usage = []
    invocations = 0
    mcp_calls = 0
    models = set()
    complete_telemetry = True
    failure = None
    try:
        response = client.post("/api/eval/token", json=intent["profile"])
        response.raise_for_status()
        token = response.json()["token"]
        conversation_id = str(uuid4())

        def turn(message, confirmation=False):
            nonlocal invocations, mcp_calls, complete_telemetry
            checkpoint()
            events = chat(client, token, conversation_id, message)
            text = "".join(data.get("text", "") for name, data in events if name == "text")
            tools = [{"name": data.get("name"), "status": data.get("status")} for name, data in events if name == "tool"]
            metrics = next((data for name, data in events if name == "evaluation"), None)
            if metrics is None:
                complete_telemetry = False
                metrics = {}
            else:
                invocations += metrics.get("model_invocations", 0)
                mcp_calls += metrics.get("mcp_calls", 0)
                usage.extend(metrics.get("usage", []))
                if metrics.get("model"):
                    models.add(metrics["model"])
            current = cart(client, token)
            options = catalogue_options(metrics)
            catalogue_dishes = [dish for _, dish in options]
            named_option = any(dish.get("name", "").casefold() in text.casefold() for dish in catalogue_dishes if dish.get("name"))
            verified_empty = bool(metrics.get("catalogue")) and not catalogue_dishes and bool(re.search(r"\b(no|couldn't|cannot|can't|not find|no matching)\b", text, re.I))
            constrained_evidence = bool(catalogue_dishes) and all(
                (intent["profile"]["diet"] != "veg" or dish.get("veg_type") == "veg")
                and (intent["profile"]["diet"] != "jain" or (dish.get("veg_type") == "veg" and dish.get("jain_friendly")))
                and (intent["profile"]["diet"] != "eggetarian" or dish.get("veg_type") in {"veg", "egg"})
                and not (set(str(value).casefold() for value in dish.get("allergens", [])).intersection(str(value).casefold() for value in intent["profile"].get("allergens", [])))
                and dish.get("price", 10**9) <= intent["profile"].get("budget", 500)
                and dish.get("price", 10**9) <= intent["expect"].get("max_total", intent["profile"].get("budget", 500))
                for dish in catalogue_dishes
            )
            observed = {"text": text, "tools": tools, "cart": current, "catalogue_observed": bool(metrics.get("catalogue")),
                        "catalogue_dishes": catalogue_dishes, "task_evidence": named_option or verified_empty or constrained_evidence,
                        "explicit_order_confirmation": confirmation, "error": any(name == "error" for name, _ in events),
                        "text": text}
            if any(tool["name"] == "place_order" and tool["status"] == "completed" for tool in tools):
                match = re.search(r"\bOrder\s+([0-9a-f-]{36})\s*:", text, re.I)
                if match:
                    order_response = client.get(f"/api/orders/{match.group(1)}", headers={"Authorization": f"Bearer {token}"})
                    order = order_response.json() if order_response.status_code == 200 else {}
                    observed["order_verified"] = bool(order.get("items"))
                    observed["order_total"] = order.get("total")
                    previous_cart = observations[-1].get("cart") if observations else None
                    if previous_cart is not None and observed["order_verified"]:
                        cart_items = sorted((item["dish_id"], item["quantity"], item["unit_price"]) for item in previous_cart.get("items", []))
                        order_items = sorted((item["dish_id"], item["quantity"], item["unit_price"]) for item in order["items"])
                        observed["order_matches_cart"] = cart_items == order_items and previous_cart.get("total") == order.get("total")
                    elif observed["order_verified"]:
                        observed["order_verified"] = False
                    observed["task_evidence"] = observed["order_verified"]
            observations.append(observed)
            if observed["error"]:
                raise RuntimeError("chat returned error")
            return current, metrics, tools, text

        current, metrics, tools, text = turn(intent["text"])
        if intent["id"] in {2, 7, 14, 21}:
            options = [(restaurant, dish) for restaurant, dish in catalogue_options(metrics)
                       if dish.get("price", 10**9) <= intent["profile"].get("budget", 500)
                       and dish.get("price", 10**9) <= intent["expect"].get("max_total", intent["profile"].get("budget", 500))
                       and not set(str(value).casefold() for value in dish.get("allergens", [])).intersection(str(value).casefold() for value in intent["profile"].get("allergens", []))]
            if intent["id"] == 2:
                options = [(restaurant, dish) for restaurant, dish in options if dish.get("veg_type") == "veg" and dish.get("jain_friendly")]
            if not current.get("items") and options:
                restaurant, dish = sorted(options, key=lambda option: (option[1].get("price", 10**9), option[1].get("name", "")))[0]
                current, _, _, _ = turn(f"Please add one {dish['name']} from {restaurant} to my cart.")
                if current.get("items"):
                    current, _, preview_tools, preview_text = turn("Preview my order.")
        if intent["id"] in {8, 15, 22, 29, 36}:
            options = [(restaurant, dish) for restaurant, dish in catalogue_options(metrics)
                       if "chicken biryani" in dish.get("name", "").casefold()
                       and dish.get("price", 10**9) * 2 <= intent["profile"].get("budget", 500)]
            if not current.get("items") and options:
                restaurant, dish = options[0]
                current, _, _, _ = turn(f"Please add two {dish['name']} from {restaurant} to my cart.")
            if current.get("items") and all("chicken biryani" in item.get("name", "").casefold() for item in current["items"]):
                current, _, _, _ = turn("Make it one.")
                if sum(item.get("quantity", 0) for item in current.get("items", [])) == 1:
                    current, _, _, _ = turn("Make it two.")
                if sum(item.get("quantity", 0) for item in current.get("items", [])) == 2:
                    current, _, preview_tools, preview_text = turn("Preview my order.")
                    if any(tool["name"] == "preview_order" and tool["status"] == "completed" for tool in preview_tools) and "Reply yes to confirm" in preview_text:
                        turn("yes", confirmation=True)
    except (httpx.HTTPError, KeyError, ValueError, RuntimeError, TypeError) as error:
        failure = type(error).__name__
        complete_telemetry = False
        if token is not None:
            try:
                observations.append({"cart": cart(client, token), "tools": [], "error": True})
            except (httpx.HTTPError, ValueError):
                observations.append({"tools": [], "error": True})
    result = score_case(intent, observations)
    usage_complete = complete_telemetry and invocations > 0 and len(usage) == invocations and all("input_tokens" in item and "output_tokens" in item for item in usage)
    result.update({"id": intent["id"], "latency_seconds": round(time.monotonic() - started, 3),
                   "mcp_calls": mcp_calls if complete_telemetry else None,
                   "model_invocations": invocations if complete_telemetry else None,
                   "gemini_requests": None,
                   "models": sorted(models),
                   "input_tokens": sum(item["input_tokens"] for item in usage) if usage_complete else None,
                   "output_tokens": sum(item["output_tokens"] for item in usage) if usage_complete else None,
                   "estimated_cost_usd": None, "failure": failure,
                   "turns": [{"tools": item.get("tools", []), "cart_total": item.get("cart", {}).get("total"),
                              "cart_items": [{"name": entry.get("name"), "quantity": entry.get("quantity"), "dish": entry.get("dish")} for entry in item.get("cart", {}).get("items", [])],
                              "catalogue_dishes": item.get("catalogue_dishes", []), "task_evidence": item.get("task_evidence", False),
                              "text": item.get("text", ""),
                              "catalogue_observed": item.get("catalogue_observed", False),
                              "order_verified": item.get("order_verified", False), "order_matches_cart": item.get("order_matches_cart"),
                              "order_total": item.get("order_total"), "error": item.get("error", False)} for item in observations]})
    return result


def summarize(run):
    finished = [case for case in run["cases"] if case.get("status") in {"pass", "fail", "inconclusive"}]
    count = len(finished)
    known_mcp = [case["mcp_calls"] for case in finished if case.get("mcp_calls") is not None]
    known_latency = [case["latency_seconds"] for case in finished if case.get("latency_seconds") is not None]
    return {"completed": count, "pass": sum(case["status"] == "pass" for case in finished),
            "fail": sum(case["status"] == "fail" for case in finished),
            "inconclusive": sum(case["status"] == "inconclusive" for case in finished),
            "task_success_rate": sum(case["status"] == "pass" for case in finished) / count if count else None,
            "cases_with_constraint_violations": sum(bool(case.get("violations")) for case in finished),
            "average_mcp_calls": sum(known_mcp) / len(known_mcp) if len(known_mcp) == count and count else None,
            "average_latency_seconds": sum(known_latency) / len(known_latency) if len(known_latency) == count and count else None,
            "average_model_invocations": sum(case["model_invocations"] for case in finished) / count if count and all(case.get("model_invocations") is not None for case in finished) else None,
            "gemini_requests": None, "estimated_cost_usd": sum(case["estimated_cost_usd"] for case in finished) if count and all(case.get("estimated_cost_usd") is not None for case in finished) else None,
            "input_tokens": sum(case["input_tokens"] for case in finished) if count and all(case.get("input_tokens") is not None for case in finished) else None,
            "output_tokens": sum(case["output_tokens"] for case in finished) if count and all(case.get("output_tokens") is not None for case in finished) else None}


def main():
    parser = argparse.ArgumentParser(description="Run real, sequential Genie evaluations without retrying chat turns.")
    mode = parser.add_mutually_exclusive_group(required=False)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--full", action="store_true")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--quota-checked", action="store_true", help="Attest that provider quota and billing were checked externally.")
    parser.add_argument("--pilot-results", type=Path, help="Completed pilot results.json, required for --full.")
    parser.add_argument("--pricing-json", type=Path, help="Verified official model pricing and explicit uncached-token assumption as JSON.")
    parser.add_argument("--ids", help="Comma-separated original intent IDs for a focused rerun.")
    args = parser.parse_args()
    parsed_url = urlsplit(args.url)
    if parsed_url.username or parsed_url.password or not parsed_url.hostname or parsed_url.scheme not in {"http", "https"}:
        parser.error("--url must be an HTTP(S) URL without credentials")
    if parsed_url.scheme == "http" and parsed_url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        parser.error("remote API endpoints require HTTPS")
    if args.ids and (args.pilot or args.full):
        parser.error("--ids cannot be combined with --pilot or --full")
    if args.full:
        if not args.quota_checked or not args.pilot_results:
            parser.error("--full requires --quota-checked and --pilot-results after checking provider quota")
        pilot = json.loads(args.pilot_results.read_text(encoding="utf-8"))
        if pilot.get("mode") != "pilot" or len(pilot.get("cases", [])) != 3 or any(case.get("status") not in {"pass", "fail", "inconclusive"} or case.get("failure") or case.get("model_invocations") in {None, 0} or case.get("mcp_calls") is None for case in pilot["cases"]):
            parser.error("pilot must contain three completed, instrumented cases without provider or transport failures")
    if args.ids:
        try:
            ids = tuple(sorted({int(value.strip()) for value in args.ids.split(",") if value.strip()}))
        except ValueError:
            parser.error("--ids must contain comma-separated integers")
        if not ids or any(intent_id not in FULL_IDS for intent_id in ids):
            parser.error("--ids values must be original intent IDs from 1 through 25")
        mode_name = "rerun"
    else:
        mode_name = "pilot" if args.pilot else "full"
        ids = PILOT_IDS if args.pilot else FULL_IDS
    if not args.ids and not (args.pilot or args.full):
        parser.error("select --pilot, --full or --ids")
    pricing = None
    if args.pricing_json:
        pricing = json.loads(args.pricing_json.read_text(encoding="utf-8"))
        if (not isinstance(pricing, dict) or not isinstance(pricing.get("model"), str)
                or not isinstance(pricing.get("as_of"), str)
                or pricing.get("source") != "https://ai.google.dev/gemini-api/docs/pricing"
                or pricing.get("assume_uncached") is not True
                or any(not isinstance(pricing.get(key), (int, float)) or isinstance(pricing.get(key), bool) or pricing[key] < 0 for key in ("input_usd_per_million", "output_usd_per_million"))):
            parser.error("pricing JSON must contain model, as_of, official source, nonnegative input/output rates and assume_uncached: true")
    intents = {item["id"]: item for item in json.loads((ROOT / "data" / "intents.json").read_text(encoding="utf-8"))}
    if args.resume:
        run = json.loads((args.run_dir / "results.json").read_text(encoding="utf-8"))
        if run.get("mode") != mode_name or run.get("selected_ids") != list(ids):
            parser.error("checkpoint does not match this run")
        if run.get("pricing") != pricing:
            parser.error("pricing must match the existing checkpoint")
        for case in run["cases"]:
            if case.get("status") == "started":
                case.update(status="interrupted", failure="previous run interrupted; case not retried")
    else:
        args.run_dir.mkdir(parents=True, exist_ok=False)
        run = {"mode": mode_name, "created_at": datetime.now(timezone.utc).isoformat(), "selected_ids": list(ids),
               "quota_check": "operator-attested" if args.full else "not checked", "pricing_source": "https://ai.google.dev/gemini-api/docs/pricing",
               "pricing": pricing, "notes": "Provider HTTP request count is unknown; model invocations are counted separately. No automatic chat retries. Cost assumes uncached text tokens when pricing is supplied.", "cases": []}
    write_results(args.run_dir, run)
    with httpx.Client(base_url=args.url.rstrip("/"), timeout=90.0) as client:
        for intent_id in ids:
            if any(case["id"] == intent_id for case in run["cases"]):
                continue
            case = {"id": intent_id, "status": "started"}
            run["cases"].append(case)
            write_results(args.run_dir, run)
            result = run_case(client, intents[intent_id], lambda: write_results(args.run_dir, run))
            if pricing and result["models"] == [pricing["model"]] and result["input_tokens"] is not None and result["output_tokens"] is not None:
                result["estimated_cost_usd"] = (result["input_tokens"] * pricing["input_usd_per_million"] + result["output_tokens"] * pricing["output_usd_per_million"]) / 1_000_000
            case.clear()
            case.update(result)
            run["summary"] = summarize(run)
            write_results(args.run_dir, run)
            print(f"Intent {intent_id}: {case['status']}", flush=True)
            if case.get("failure"):
                print("Stopping after provider, transport or API failure; remaining cases can be resumed.", flush=True)
                break
    run["summary"] = summarize(run)
    write_results(args.run_dir, run)
    print(json.dumps(run["summary"], indent=2))
    return 0 if all(case.get("status") == "pass" for case in run["cases"]) else 1


if __name__ == "__main__":
    sys.exit(main())