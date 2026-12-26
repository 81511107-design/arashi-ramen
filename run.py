"""本機開發啟動入口."""

import os
from app import create_app

app = create_app()

if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "1") == "1"
    print(f"\n🍜 嵐屋拉麵內用點餐系統已啟動：http://127.0.0.1:{port}/?table=01")
    print(f"🔧 店家後台：http://127.0.0.1:{port}/admin\n")
    app.run(host=host, port=port, debug=debug)
