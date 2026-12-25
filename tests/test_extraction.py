"""No AWS calls are made by this suite, even with a valid local profile."""
from io import BytesIO
import unittest
from unittest.mock import patch

import boto3
from botocore.exceptions import NoCredentialsError
from botocore.stub import Stubber
from PIL import Image

from app import app
from extract import MAX_BYTES, REGION, SAMPLES, parse_response, prepare_image


def jpeg_with_rotation():
    out = BytesIO()
    orientation = Image.Exif()
    orientation[274] = 6
    Image.new("RGB", (120, 80), "white").save(out, format="JPEG", exif=orientation)
    return out.getvalue()


class ProjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = (SAMPLES / "marina-coffee.png").read_bytes()
        cls.textract = boto3.client("textract", region_name="ap-south-1",
                                    aws_access_key_id="unused-for-tests",
                                    aws_secret_access_key="unused-for-tests")

    def setUp(self):
        self.http = app.test_client()
        factory = patch("extract.boto3.Session")
        self.session = factory.start()
        self.addCleanup(factory.stop)
        self.session.return_value.client.return_value = self.textract
        self.stub = Stubber(self.textract)
        self.stub.activate()
        self.addCleanup(self.stub.deactivate)

    def send(self, data):
        return self.http.post("/api/extract", data=data, content_type="application/octet-stream",
                              headers={"X-LineLens": "extract", "Origin": "http://localhost"})

    def test_home_and_demo_never_call_aws(self):
        response = self.http.get("/")
        self.assertIn(b"Marina Coffee", response.data)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        with self.http.get("/sample.png") as preview:
            self.assertEqual(preview.data, self.image)
        self.session.assert_not_called()

    def test_exact_textract_request_and_response(self):
        box = {"Left": 0.1, "Top": 0.4, "Width": 0.3, "Height": 0.1}
        blocks = [
            {"BlockType": "PAGE"},
            {"BlockType": "LINE", "Text": "New text", "Confidence": 98.0,
             "Geometry": {"BoundingBox": box}},
            {"BlockType": "WORD", "Text": "New", "Confidence": 12.1},
            {"BlockType": "LINE", "Text": "Amount 50", "Confidence": 88.5},
        ]
        self.stub.add_response("detect_document_text", {"Blocks": blocks},
                               {"Document": {"Bytes": self.image}})
        response = self.send(self.image)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["text"], "New text\nAmount 50")
        self.assertEqual(data["source"], "Amazon Textract")
        self.assertEqual(data["region"], REGION)
        self.assertEqual(data["mean_confidence"], 93.25)
        self.assertEqual(data["lines"][0]["box"], box)
        self.stub.assert_no_pending_responses()

    def test_empty_result(self):
        data = parse_response({"Blocks": [{"BlockType": "PAGE"}]})
        self.assertEqual(data["text"], "")
        self.assertIsNone(data["mean_confidence"])
        self.assertEqual(data["lines"], [])

    def test_zero_and_missing_confidence(self):
        data = parse_response({"Blocks": [
            {"BlockType": "LINE", "Text": "Text"},
            {"BlockType": "LINE", "Text": "Text 2", "Confidence": 0},
        ]})
        self.assertEqual(data["mean_confidence"], 0)
        self.assertIsNone(data["lines"][0]["confidence"])

    def test_phone_photo(self):
        data = prepare_image(jpeg_with_rotation())
        with Image.open(BytesIO(data)) as result:
            self.assertEqual(result.size, (80, 120))
            self.assertEqual(result.getexif().get(274, 1), 1)

    def test_unreadable_files(self):
        for data, status in [(b"", 400), (b"%PDF document", 415), (self.image[:100], 415)]:
            with self.subTest(status=status):
                self.assertEqual(self.send(data).status_code, status)
        self.session.assert_not_called()

    def test_too_large_in_bytes(self):
        self.assertEqual(self.send(b"x" * (MAX_BYTES + 1)).status_code, 413)
        self.session.assert_not_called()

    def test_too_large_in_pixels(self):
        buffer = BytesIO()
        Image.new("L", (10001, 1)).save(buffer, format="PNG")
        self.assertEqual(self.send(buffer.getvalue()).status_code, 400)
        self.session.assert_not_called()

    def test_missing_aws_profile(self):
        self.session.side_effect = NoCredentialsError()
        response = self.send(self.image)
        self.assertEqual(response.status_code, 401)
        self.assertIn("sign-in", response.json["error"])

    def test_aws_errors_are_safe_and_actionable(self):
        for code, status in [("AccessDeniedException", 403), ("ExpiredToken", 401),
                             ("ThrottlingException", 429), ("BadDocumentException", 400),
                             ("InternalServerError", 502)]:
            with self.subTest(code=code):
                self.stub.add_client_error("detect_document_text", code, "PRIVATE-DIAGNOSTIC")
                response = self.send(self.image)
                self.assertEqual(response.status_code, status)
                self.assertNotIn(b"PRIVATE-DIAGNOSTIC", response.data)
        self.stub.assert_no_pending_responses()

    def test_reject_cross_origin_and_missing_header(self):
        for headers in [{}, {"Origin": "https://example.org", "X-LineLens": "extract"}]:
            response = self.http.post("/api/extract", data=self.image, headers=headers)
            self.assertEqual(response.status_code, 403)
        self.session.assert_not_called()


if __name__ == "__main__":
    unittest.main()
