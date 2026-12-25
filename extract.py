"""Amazon Textract OCR. Use this module from app.py or run it directly."""
import argparse
import json
import os
import sys
from io import BytesIO
from pathlib import Path
from statistics import mean

import boto3
from botocore import exceptions as aws
from botocore.config import Config
from PIL import Image, ImageOps

SAMPLES = Path(__file__).resolve().parent / "samples"
REGION = os.getenv("AWS_DEFAULT_REGION") or os.getenv("AWS_REGION") or "ap-south-1"
MAX_BYTES = 5_000_000
MAX_PIXELS = 25_000_000  # Local memory guard in addition to the service limits.


class ExtractionError(Exception):
    """A message suitable for the user, without credential or document details."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def prepare_image(data):
    """Check the actual image content and make rotated phone photos upright."""
    if not data:
        raise ExtractionError("The selected file is empty.")
    if len(data) > MAX_BYTES:
        raise ExtractionError("Choose an image of 5 MB or less.", 413)
    try:
        with Image.open(BytesIO(data), formats=("JPEG", "PNG")) as image:
            if max(image.size) > 10_000 or image.width * image.height > MAX_PIXELS:
                raise ExtractionError("Resize to 25 megapixels or less and at most 10,000 pixels per side.")
            if getattr(image, "is_animated", False):
                raise ExtractionError("Choose a still image instead of an animation.")
            image.load()
            if image.getexif().get(274, 1) != 1:
                out = BytesIO()
                ImageOps.exif_transpose(image).save(out, format=image.format, quality=95)
                data = out.getvalue()
                if len(data) > MAX_BYTES:
                    raise ExtractionError("After rotation the image exceeds 5 MB. Resize it first.", 413)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise ExtractionError("Use a readable JPEG or PNG image.", 415) from error
    return data


def parse_response(response, *, demo=False):
    """Collect LINE blocks once, ignoring the PAGE and duplicate WORD data."""
    lines = []
    for block in response.get("Blocks", []):
        if block.get("BlockType") != "LINE" or not block.get("Text", "").strip():
            continue
        lines.append({
            "text": block["Text"],
            "confidence": block.get("Confidence"),
            "box": block.get("Geometry", {}).get("BoundingBox"),
        })

    scores = [line["confidence"] for line in lines if line["confidence"] is not None]
    return {
        "source": "sample" if demo else "Amazon Textract",
        "region": None if demo else REGION,
        "text": "\n".join(line["text"] for line in lines),
        "mean_confidence": round(mean(scores), 2) if scores else None,
        "lines": lines,
    }


def sample_result():
    """Load a synthetic response for one known receipt. No network call."""
    response = json.loads((SAMPLES / "demo-response.json").read_text(encoding="utf-8"))
    return parse_response(response, demo=True)


def extract_text(data):
    """Validate, send bytes directly to Textract, then return a compact result."""
    image_bytes = prepare_image(data)
    try:
        # Credentials are resolved by Boto3, never supplied by the browser.
        client = boto3.Session().client(
            "textract", region_name=REGION,
            config=Config(connect_timeout=5, read_timeout=35,
                          retries={"mode": "standard", "total_max_attempts": 2}),
        )
        response = client.detect_document_text(Document={"Bytes": image_bytes})
    except (aws.NoCredentialsError, aws.PartialCredentialsError, aws.ProfileNotFound,
            aws.CredentialRetrievalError, aws.TokenRetrievalError, aws.LoginError,
            aws.SSOError) as error:
        raise ExtractionError("AWS sign-in is missing or expired. Check your profile and sign in again.", 401) from error
    except aws.ClientError as error:
        code = error.response.get("Error", {}).get("Code")
        if code in {"AccessDenied", "AccessDeniedException"}:
            raise ExtractionError("This AWS identity needs textract:DetectDocumentText permission.", 403) from error
        if code in {"ExpiredTokenException", "ExpiredToken", "InvalidSignatureException",
                    "UnrecognizedClientException", "InvalidClientTokenId"}:
            raise ExtractionError("AWS could not validate your session. Sign in again.", 401) from error
        if code in {"DocumentTooLargeException", "BadDocumentException",
                    "InvalidParameterException", "UnsupportedDocumentException"}:
            raise ExtractionError("Textract could not read this image. Export a smaller JPG or PNG and retry.") from error
        if code in {"ThrottlingException", "ProvisionedThroughputExceededException"}:
            raise ExtractionError("AWS is limiting requests. Wait briefly and retry.", 429) from error
        raise ExtractionError("AWS could not process the request. Check your account and region.", 502) from error
    except aws.BotoCoreError as error:
        raise ExtractionError("Cannot reach Textract. Check your network, AWS profile and region.", 502) from error
    return parse_response(response)


def main():
    parser = argparse.ArgumentParser(description="Extract text from one JPEG or PNG using Amazon Textract.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("image", nargs="?", type=Path, help="Image to send to AWS. Charges may apply.")
    source.add_argument("--demo", action="store_true", help="Use the sample receipt without AWS.")
    parser.add_argument("--json", action="store_true", help="Include confidence scores and line coordinates.")
    args = parser.parse_args()
    try:
        if args.demo:
            result = sample_result()
        else:
            with args.image.open("rb") as file:
                result = extract_text(file.read(MAX_BYTES + 1))
    except (OSError, ExtractionError) as error:
        parser.exit(1, f"{error}\n")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else result["text"])


if __name__ == "__main__":
    main()
