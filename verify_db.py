from getpass import getpass
from dotenv import set_key
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

# Supabase se copied URL, password placeholder ke saath
raw = input('Session pooler URL: ').strip()
raw = raw.replace('[YOUR-PASSWORD]', 'placeholder')
raw = raw.replace('[YOUR-DATABASE-PASSWORD]', 'placeholder')

password = getpass('New database password: ')
url = make_url(raw).set(
    drivername='postgresql+psycopg',
    password=password,
)

try:
    engine = create_engine(url, connect_args={'connect_timeout': 10})
    with engine.connect() as conn:
        conn.execute(text('SELECT 1'))
except Exception:
    print('Connection failed. Recheck the Supabase project and password.')
else:
    set_key('.env', 'DATABASE_URL', url.render_as_string(hide_password=False))
    print('Connection successful. .env updated.')