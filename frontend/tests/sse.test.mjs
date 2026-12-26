import assert from 'node:assert/strict'
import { test } from 'node:test'
import { readChatStream } from '../src/api.ts'

test('parses SSE across arbitrary UTF-8 and CRLF chunk boundaries', async () => {
  const bytes = new TextEncoder().encode('event: text\r\ndata: {"type":"text","text":"Total: ₹184"}\r\n\r\nevent: done\ndata: {}\n\n')
  const stream = new ReadableStream({
    start(controller) {
      for (let offset = 0; offset < bytes.length; offset += 3) controller.enqueue(bytes.slice(offset, offset + 3))
      controller.close()
    },
  })
  const events = []
  await readChatStream(stream, (name, data) => events.push([name, data]))
  assert.deepEqual(events, [['text', { type: 'text', text: 'Total: ₹184' }], ['done', {}]])
})

test('reports an interrupted stream without retrying', async () => {
  const stream = new ReadableStream({ start(controller) { controller.close() } })
  await assert.rejects(() => readChatStream(stream, () => {}), /ended before the reply completed/)
})