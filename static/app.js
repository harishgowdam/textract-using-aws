"use strict";
const byId = id => document.getElementById(id);
const offline = document.body.dataset.offline === "yes";
const sample = JSON.parse(byId("sampleData").textContent);
const picture = byId("image"), canvas = byId("canvas"), paper = byId("paper");
const editor = byId("editor"), tabs = document.querySelectorAll("[data-tab]");
const sampleURL = picture.src;
let result, file, imageURL, scale = 1, selected = -1, busy = false, toastTimer;

function notify(message) {
  clearTimeout(toastTimer);
  byId("toast").textContent = message;
  byId("toast").hidden = false;
  toastTimer = setTimeout(() => byId("toast").hidden = true, 2600);
}
function showError(message = "") {
  byId("error").hidden = !message;
  byId("error").textContent = message;
  if (message) byId("error").scrollIntoView({block:"nearest"});
}
byId("explain").onclick = () => byId("about").showModal();
byId("closeAbout").onclick = () => byId("about").close();
function showGuide() {
  byId("about").close();
  byId("instructions").showModal();
}
byId("guide").onclick = byId("help").onclick = showGuide;
byId("exit").onclick = () => byId("instructions").close();
if (offline) byId("run").onclick = showGuide;

// The bounding boxes use fractions of the original image size, so they also
// line up when zooming. The "Fit" size accounts for the panel's padding.
function sizeImage() {
  if (!picture.naturalWidth) return;
  const w = picture.naturalWidth, h = picture.naturalHeight;
  const ratio = Math.min((canvas.clientWidth - 40)/w, (canvas.clientHeight - 44)/h, 1) * scale;
  paper.style.width = w * ratio + "px";
  paper.style.height = h * ratio + "px";
  byId("dimensions").textContent = w + " × " + h + " px";
  byId("fit").textContent = scale === 1 ? "Fit" : Math.round(100 * scale) + "%";
  byId("out").disabled = scale <= 0.5;
  byId("in").disabled = scale >= 3;
}
function zoom(value) {
  scale = value;
  sizeImage();
  canvas.scrollLeft = (canvas.scrollWidth - canvas.clientWidth) / 2;
  canvas.scrollTop = (canvas.scrollHeight - canvas.clientHeight) / 2;
  if (selected >= 0) locate(selected);
}
byId("out").onclick = () => zoom(scale - 0.25);
byId("in").onclick = () => zoom(scale + 0.25);
byId("fit").onclick = () => zoom(1);
picture.onload = () => zoom(1);
new ResizeObserver(sizeImage).observe(canvas);
sizeImage();

const lowScore = line => line.confidence != null && line.confidence < 90;
function locate(index) {
  const highlight = byId("highlight");
  const rows = byId("lines").children;
  if (rows[selected]) rows[selected].setAttribute("aria-pressed", "false");
  selected = index;
  if (rows[index]) rows[index].setAttribute("aria-pressed", "true");
  const line = result?.lines[index], box = line?.box;
  highlight.hidden = !box;
  if (!box) return;
  highlight.classList.toggle("low", lowScore(line));
  Object.assign(highlight.style, {
    left: box.Left * 100 + "%", top: box.Top * 100 + "%",
    width: box.Width * 100 + "%", height: box.Height * 100 + "%"
  });
  canvas.scrollLeft = (box.Left + box.Width/2)*paper.clientWidth - canvas.clientWidth/2;
  canvas.scrollTop = (box.Top + box.Height/2)*paper.clientHeight - canvas.clientHeight/2;
}
function switchView(view) {
  const review = view === "review";
  editor.hidden = review;
  byId("review").hidden = !review;
  tabs.forEach(tab => tab.setAttribute("aria-pressed", String(tab.dataset.tab === view)));
  if (!review || !result.lines.length) return locate(-1);
  const index = Math.max(0, result.lines.findIndex(lowScore));
  locate(index);
  const target = byId("lines").children[index];
  const parent = byId("review");
  parent.scrollTop = 0;
  if (target.getBoundingClientRect().bottom > parent.getBoundingClientRect().bottom) {
    parent.scrollTop = target.getBoundingClientRect().top - parent.getBoundingClientRect().top - parent.clientHeight/2;
  }
}
tabs.forEach(tab => tab.onclick = () => switchView(tab.dataset.tab));

function countText() {
  const words = editor.value.match(/\S+/g)?.length || 0;
  const lines = editor.value ? editor.value.split("\n").length : 0;
  byId("count").textContent = lines + (lines === 1 ? " line" : " lines") + " · " + words + (words === 1 ? " word" : " words");
  byId("copyBtn").disabled = byId("txt").disabled = !editor.value.trim();
  byId("restore").hidden = editor.value === result.text;
}
editor.oninput = countText;
byId("restore").onclick = () => {
  if (!confirm("Discard edits and restore the original extracted text?")) return;
  editor.value = result.text;
  countText();
  switchView("edit");
};
function canReplace() {
  return !result || editor.value === result.text || confirm("Discard your unsaved text edits and change images?");
}

function showResult(data) {
  result = data;
  byId("output").hidden = byId("copyBtn").hidden = false;
  byId("ready").hidden = true;
  byId("note").textContent = data.source === "sample"
    ? "Sample text and confidence scores are simulated. No image was sent to AWS."
    : "Processed by Amazon Textract in " + data.region + ". Review scores refer to the original text.";
  editor.value = data.text;
  editor.placeholder = data.text ? "" : "No text detected. Try a sharper image with larger, well-lit text.";
  countText();
  const scores = data.lines.filter(lowScore).length;
  byId("flag").hidden = !scores;
  byId("flag").textContent = scores;
  byId("flag").title = scores + " below 90% confidence";
  byId("confidence").textContent = data.mean_confidence == null ? "" : data.mean_confidence.toFixed(1) + "% avg.";
  tabs[1].disabled = !data.lines.length;
  byId("lines").replaceChildren();
  data.lines.forEach((line, index) => {
    const row = document.createElement("button");
    row.classList.toggle("low", lowScore(line));
    row.setAttribute("aria-pressed","false");
    const number = document.createElement("span"), text = document.createElement("span");
    const score = document.createElement("strong");
    number.textContent = String(index+1).padStart(2,"0");
    text.textContent = line.text;
    score.textContent = line.confidence == null ? "—" : line.confidence.toFixed(1) + "%";
    row.append(number, text, score);
    row.onclick = () => {
      locate(index);
      if (!line.box) notify("No image location for this line.");
      else if (matchMedia("(max-width: 830px)").matches) canvas.scrollIntoView({block:"center"});
    };
    byId("lines").append(row);
  });
  switchView("edit");
}
function changeImage(nextFile, nextURL) {
  showError();
  locate(-1);
  if (imageURL) URL.revokeObjectURL(imageURL);
  file = nextFile;
  imageURL = nextURL;
  picture.src = imageURL || sampleURL;
  picture.alt = file ? "Selected image preview" : "Marina Coffee sample receipt";
  byId("filename").textContent = file?.name || "marina-coffee.png";
  byId("demo").hidden = byId("saveImage").hidden = !!file;
  byId("loadSample").hidden = !file;
  byId("output").hidden = byId("copyBtn").hidden = !!file;
  byId("ready").hidden = !file;
  result = null;
  editor.value = "";
  byId("lines").replaceChildren();
  if (!file) return showResult(sample);
  byId("note").textContent = "Local preview. Only Extract text sends this image to AWS.";
  byId("readyTitle").textContent = "Ready to extract";
}
byId("loadSample").onclick = () => {
  if (!busy && canReplace()) { selection++; changeImage(null, null); }
};
let selection = 0;
async function choose(files) {
  if (offline || busy || !files.length) return;
  const next = files[0], id = ++selection;
  if (files.length > 1) return showError("Select just one image at a time.");
  if (!next.size || next.size > 5000000) return showError("Choose a non-empty image of 5 MB or less.");
  const signature = new Uint8Array(await next.slice(0, 8).arrayBuffer());
  const jpg = signature[0] === 255 && signature[1] === 216 && signature[2] === 255;
  const png = signature.join() === "137,80,78,71,13,10,26,10";
  if (!jpg && !png) return showError("Choose a JPG or PNG file.");
  const url = URL.createObjectURL(next), check = new Image();
  check.src = url;
  try {
    await check.decode();
    if (id !== selection || busy) return;
    const w = check.naturalWidth, h = check.naturalHeight;
    if (Math.max(w,h) > 10000 || w*h > 25000000) return showError("Resize to 25 megapixels or less and at most 10,000 pixels per side.");
    if (canReplace()) changeImage(next, url);
  } catch {
    showError("Your browser could not display this image. Try another JPG or PNG.");
  } finally {
    if (url !== imageURL) URL.revokeObjectURL(url);
  }
}

if (!offline) {
  byId("uploadBtn").onclick = () => byId("file").click();
  byId("file").onchange = event => {
    choose(Array.from(event.target.files));
    event.target.value = "";
  };
  document.addEventListener("paste", event => {
    if (event.clipboardData.files.length && !document.querySelector("dialog[open]")) {
      event.preventDefault();
      choose(event.clipboardData.files);
    }
  });
  document.ondragover = event => {
    event.preventDefault();
    if (!busy && event.dataTransfer.types.includes("Files")) byId("drop").hidden = false;
  };
  document.ondragleave = event => { if (!event.relatedTarget) byId("drop").hidden = true; };
  document.ondrop = event => {
    event.preventDefault();
    byId("drop").hidden = true;
    if (!document.querySelector("dialog[open]")) choose(event.dataTransfer.files);
  };
  byId("extract").onclick = async () => {
    if (!file || busy) return;
    busy = true;
    showError();
    byId("extract").disabled = byId("uploadBtn").disabled = byId("loadSample").disabled = true;
    byId("readyTitle").textContent = "Reading image…";
    byId("note").textContent = "Waiting for Amazon Textract.";
    try {
      const response = await fetch("/api/extract", {
        method:"POST", body:file, headers:{"X-LineLens":"extract","Content-Type":"application/octet-stream"}
      });
      const data = await response.json();
      if (response.ok) {
        showResult(data);
      } else {
        showError(data.error || "Extraction failed. Check your AWS setup.");
      }
    } catch {
      showError("Could not get a response. Check that the Python app is running.");
    } finally {
      if (!result) {
        byId("readyTitle").textContent = "Extraction failed";
        byId("note").textContent = "No result received. Check the error before trying again.";
      }
      busy = false;
      byId("extract").disabled = byId("uploadBtn").disabled = byId("loadSample").disabled = false;
    }
  };
}

byId("copyBtn").onclick = async () => {
  try {
    await navigator.clipboard.writeText(editor.value);
    notify("Text copied");
  } catch {
    switchView("edit");
    editor.select();
    notify("Press Ctrl+C or Cmd+C to copy the selection.");
  }
};
function save(content, extension, type) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([content], {type}));
  a.download = (file?.name || "marina-coffee").replace(/\.[^.]+$/, "") + "." + extension;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
byId("txt").onclick = () => save(editor.value, "txt", "text/plain;charset=utf-8");
byId("json").onclick = () => save(JSON.stringify({...result, edited_text:editor.value}, null, 2), "json", "application/json");
showResult(sample);
