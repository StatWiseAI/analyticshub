from dotenv import load_dotenv

load_dotenv()  # must run before the app reads its configuration

from analyticshub.app import create_app  # noqa: E402

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
