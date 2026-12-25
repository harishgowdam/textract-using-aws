# LineLens · Image Text Extraction with Amazon Textract

Turn a JPG or PNG into editable text. Compare each detected line with its exact location in the photo, fix recognition errors, and export your work as **TXT** or **JSON**.

The included receipt (`samples/marina-coffee.png`) is fictional. The app and notebook start with a **simulated Textract response** (100% offline, no AWS charges). Live recognition requires an AWS account and sends the selected image to Amazon Textract. Review [AWS pricing](https://aws.amazon.com/textract/pricing/) before making live requests.

## Output Screenshots

### 1. Extracted Text (`Edit text` view)
Side-by-side preview of the source receipt and the extracted editable text, with average confidence score (`98.3% avg.`), word/line counts, and one-click **Copy**, **JSON**, and **Save TXT** exports.

![LineLens Edit text view](docs/screenshots/01-edit-text.png)

### 2. Confidence Review & Bounding-Box Highlight (`Review lines` view)
Lines scoring below **90%** are flagged with an amber badge (here line 7: `1 Banana bread 90.00` at `88.6%`). Selecting any line highlights its bounding box directly on the source image.

![LineLens Review lines view](docs/screenshots/02-review-lines.png)

### 3. Built-in Workflow Guide (`How it works`)
Step-by-step explanation of the image check, `detect_document_text` call, review flow, and export options right inside the app.

![LineLens How it works dialog](docs/screenshots/03-how-it-works.png)

---

## 1. Try the Project Offline (Windows)

1. Clone or download this repository and open the project folder (`LineLens`).
2. Install [Python](https://www.python.org/downloads/) (Python 3.11 or 3.12 recommended; Python 3.13 also works).
3. Double-click **`start_windows.bat`**. On first launch it creates a local `.venv` folder and installs dependencies from `requirements.txt`. Keep the terminal window open.
4. Open [http://127.0.0.1:8000](http://127.0.0.1:8000) if your browser does not open automatically.
5. Click **Review lines** and select line **07** (`1 Banana bread 90.00`, `88.6%`) to highlight it on the receipt. Switch back to **Edit text**, edit a word, and click **Save TXT** or **JSON**.
6. Press **`Ctrl+C`** in the terminal to stop the server.

The sample receipt shows **10 lines** and a total of **INR 370.00**, with zero AWS requests.

### Manual start in PowerShell

Run these commands from the folder containing `app.py` (no script activation required):

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py --open
```

If the `py` launcher is unavailable, replace `py -3` with `python`.

### Manual start on macOS or Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py --open
```

## 2. Connect AWS for Your Own Images

### Get permission

Use a **non-root IAM identity**. The app needs only the single AWS action `textract:DetectDocumentText`. The included [textract-policy.json](textract-policy.json) provides the exact least-privilege policy. No S3 bucket is required.

If you administer your own IAM role, open **IAM → Roles → your role → Add permissions → Create inline policy**, select **JSON**, paste [textract-policy.json](textract-policy.json), and name it **LineLensDetectText**. If your account is managed by a college or company, ask your administrator to grant that action to your assigned role or permission set.

### Install AWS CLI v2 (Windows)

```powershell
winget install -e --id Amazon.AWSCLI
```

Close and reopen PowerShell so Windows picks up the `aws` command on `PATH` (if installed per-user, it lives under `%LOCALAPPDATA%\Programs\Amazon\AWSCLIV2`).

### Choose one sign-in method

**Existing AWS profile.** Replace `linelens` below with your profile name (or omit the profile options and `AWS_PROFILE` line to use your default profile). The app uses standard Boto3 credential discovery.

**IAM console user or federated role.** Requires AWS CLI v2.32.0 or newer and the AWS managed policy `SignInLocalDevelopmentAccess`.

```powershell
aws --version
aws login --profile linelens
```

When prompted for a region, choose a supported Textract region such as **`ap-south-1`** (Mumbai), then complete the browser sign-in.

**IAM Identity Center (SSO).** Use your organization's access portal URL and SSO region, and name the CLI profile `linelens`:

```powershell
aws configure sso
aws sso login --profile linelens
```

Never put access keys, secret keys, passwords, or session tokens in the code, browser, notebook, or Git repository.

### Start LineLens with your AWS profile

Run these commands in the same PowerShell window inside the `LineLens` folder:

```powershell
cd LineLens
$env:AWS_PROFILE = "linelens"
$env:AWS_DEFAULT_REGION = "ap-south-1"
aws sts get-caller-identity
.\start_windows.bat
```

On macOS or Linux:

```bash
export AWS_PROFILE=linelens
export AWS_DEFAULT_REGION=ap-south-1
aws sts get-caller-identity
.venv/bin/python app.py --open
```

LineLens uses `AWS_DEFAULT_REGION`, then `AWS_REGION`, and defaults to `ap-south-1` (Mumbai).

### Sign out / avoid unexpected charges

Amazon Textract (`DetectDocumentText`) is **pay-per-page** — there are no running servers, S3 buckets, or idle monthly charges from LineLens. When you finish using live mode:

```powershell
aws logout --profile linelens
Remove-Item Env:AWS_PROFILE, Env:AWS_DEFAULT_REGION -ErrorAction SilentlyContinue
```

## 3. Make a live request

1. Choose **Upload image**. For a safe first test, select the included **samples/marina-coffee.png**. You can also drop or paste an image. Selecting a file only previews it.
2. Select **Extract text** to send it to AWS. This is a live, potentially billable request even if you manually select the example PNG.
3. Check the result against the image, especially names, dates and amounts. AWS can split price columns into different lines. Real scores and line counts may differ from the example.
4. Use **Copy** or **Save TXT** for your edited text. **JSON** includes original text, edited text, confidence scores and normalized bounding boxes. Review mode always shows the original OCR result.
5. Save before closing the page. **Load sample** returns to the simulated example.

## How the code works

The browser sends image bytes to a local Python endpoint. Pillow verifies the file and corrects phone photo orientation. Boto3 calls the synchronous DetectDocumentText operation. Textract sends back text blocks and geometry. The following simplified excerpt shows the main idea.

```python
response = client.detect_document_text(Document={"Bytes": image_bytes})
lines = [block["Text"] for block in response["Blocks"]
         if block["BlockType"] == "LINE"]
text = "\n".join(lines)
```

A LINE already includes its words. Appending WORD blocks too would repeat the text. Keeping response order is simple, although complex columns may need manual reordering.

For each line the app retains its confidence and bounding box. Coordinates are fractions of the image width and height. For example, a Left value of 0.25 on a 720-pixel image starts 180 pixels from the left edge. The average uses all available original line scores. The 90% review threshold is a project choice. Confidence is a model estimate and cannot guarantee the text is correct.

| File | Purpose |
| --- | --- |
| extract.py | Image checks, AWS call, response parsing and command-line interface |
| app.py | Local Flask routes and Waitress server |
| templates/index.html | Page structure and help dialogs |
| static/app.js and static/style.css | Preview, line highlighting, editing and downloads |
| samples/ | Fictional receipt and matching simulated AWS response |
| textract-policy.json | Minimum Textract action for this project |
| Learn_Textract.ipynb | Optional walkthrough for VS Code or Jupyter |
| tests/test_extraction.py | Automated tests with the AWS SDK stubber |

## Command line and tests

Run in PowerShell after installing dependencies. On macOS or Linux replace `.\.venv\Scripts\python.exe` with `.venv/bin/python`.

```powershell
# Offline example
.\.venv\Scripts\python.exe extract.py --demo

# Automated tests. These require no AWS account.
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# Live request using your configured AWS session. Charges may apply.
.\.venv\Scripts\python.exe extract.py "samples\marina-coffee.png" --json
```

To explore the optional notebook, open it with the VS Code Jupyter extension. Use the project's virtual environment as the kernel. If prompted, install ipykernel into that environment. All cells run offline by default.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Python or py is missing | Install Python with the launcher. Reopen the terminal. |
| Port 8000 is busy | Stop the previous server or use `python app.py --port 8001 --open` with the virtual environment's Python. |
| Sign-in missing or expired | Renew the login using the same profile and sign-in method. Verify it with `aws sts get-caller-identity` in the same terminal. |
| Access denied | Check that the active identity has `textract:DetectDocumentText` and that your account allows the selected region. |
| No text found | Crop around the text, avoid glare, improve lighting and try a sharper image. |
| Unsupported image | Export to JPEG or PNG. The app accepts a single still image up to 5,000,000 bytes, 10,000 pixels per side and 25 megapixels total. |
| The receipt shows without AWS | The initial view is the simulated sample. Upload a file and select Extract text for an actual AWS request. |

## Scope and privacy

This is a single-user project bound to your computer's loopback interface. Keep it local. The application has no sign-in screen for other users, public hosting configuration or persistent document database. It does not save uploads to an application directory. Live processing transmits the image to AWS. Choose only images you have permission to process. Downloads remain on your device.

The project caps direct uploads at 5 MB because the [AWS Document.Bytes description](https://docs.aws.amazon.com/textract/latest/APIReference/API_Document.html) gives that smaller figure alongside a larger length constraint. The 25-megapixel cap limits local memory use.

The project extracts lines from one JPG or PNG at a time. It does not reconstruct tables, parse invoice fields or process multi-page PDFs. These would need different handling.

## Official references

- [DetectDocumentText and block types](https://docs.aws.amazon.com/textract/latest/APIReference/API_DetectDocumentText.html)
- [Textract document limits](https://docs.aws.amazon.com/textract/latest/dg/limits-document.html) and [supported regions](https://docs.aws.amazon.com/general/latest/gr/textract.html)
- [AWS permissions for Textract](https://docs.aws.amazon.com/service-authorization/latest/reference/list_textract.html)
- [Boto3 credentials](https://docs.aws.amazon.com/boto3/latest/guide/credentials.html), [CLI console login](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html) and [SSO](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html)
