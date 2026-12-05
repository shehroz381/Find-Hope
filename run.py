import os
import sys
from app import create_app
from app.utils.db_seed import seed_database

app = create_app(os.environ.get('FLASK_ENV', 'default'))

with app.app_context():
    seed_database(app)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', '1') == '1'
    print(f"[*] Starting Missing Person Tracking System on http://127.0.0.1:{port}")
    app.run(host='0.0.0.0', port=port, debug=debug)
