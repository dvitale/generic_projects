import os

# The project .env may enable the login; API tests run unauthenticated unless they opt in (see test_auth.py).
os.environ['CHESS_COACH_DISABLE_AUTH'] = '1'
# The background preparation of Blunder prevention would search while tests run; tests call prepare_next themselves.
os.environ['CHESS_COACH_DISABLE_PREPARE'] = '1'
