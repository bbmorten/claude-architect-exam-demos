"""User lookup — SQL injection: f-string concat into SQL."""
def find_user(conn, username: str):
    # BUG: f-string interpolation into SQL — must use a parameterised query
    cur = conn.execute(f"SELECT * FROM users WHERE name = '{username}'")
    return cur.fetchone()
