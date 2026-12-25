"""LineLens local web interface. Start with python app.py."""
import argparse
import threading
import webbrowser

from flask import Flask, jsonify, render_template, request, send_from_directory
from waitress import create_server

from extract import ExtractionError, MAX_BYTES, REGION, SAMPLES, extract_text, sample_result

app = Flask(__name__)
app.config.update(MAX_CONTENT_LENGTH=MAX_BYTES, TRUSTED_HOSTS=["localhost", "127.0.0.1"])


@app.after_request
def response_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
        "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    )
    return response


@app.get("/")
def home():
    return render_template("index.html", sample=sample_result(), region=REGION,
                           image_url="/sample.png", offline=False)


@app.get("/sample.png")
def receipt():
    return send_from_directory(SAMPLES, "marina-coffee.png")


@app.post("/api/extract")
def process_image():
    # Browser requests must originate in this local interface. No CORS enabled.
    origin = request.headers.get("Origin")
    if (origin and origin != request.host_url.rstrip("/")) or request.headers.get("X-LineLens") != "extract":
        return jsonify(error="Use the local LineLens page to send images."), 403
    # The raw body is the file. No filenames, temporary upload folders or S3 bucket.
    result = extract_text(request.get_data(cache=False))
    return jsonify(result)


@app.errorhandler(ExtractionError)
def extraction_error(error):
    return jsonify(error=str(error)), error.status


@app.errorhandler(413)
def too_large(_error):
    return jsonify(error="Choose an image of 5 MB or less."), 413


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run LineLens on this computer only.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--open", action="store_true", help="Open the app in your browser")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}"
    server = create_server(app, host="127.0.0.1", port=args.port, threads=2,
                           inbuf_overflow=MAX_BYTES + 1, max_request_body_size=MAX_BYTES + 1)
    print(f"Open {url}  |  Textract region {REGION}  |  Ctrl+C to stop", flush=True)
    if args.open:
        threading.Timer(0.4, webbrowser.open, args=(url,)).start()
    server.run()
