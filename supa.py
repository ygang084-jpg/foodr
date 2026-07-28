from supabase import create_client

from config import SUPABASE_ANON_KEY, SUPABASE_URL


def get_client():
    return create_client(SUPABASE_URL, SUPABASE_ANON_KEY)


def get_client_for_session(access_token, refresh_token):
    client = get_client()
    client.auth.set_session(access_token, refresh_token)
    return client
