// ---------- 语音输入：麦克风按钮（录音 → 转写 → 填入输入框） ----------
// 录音走浏览器 MediaRecorder（WebView2 与普通浏览器都支持，opus/webm）；
// 转写交给后端配置的服务（设置  语音输入）。不做 WebView2 内置 SpeechRecognition：
// 实测它在 WebView2 里能 onstart 但永远拿不到结果（无 Google 服务）。
const voiceBtn = document.getElementById("voice-btn");
let voiceRecorder = null;
let voiceChunks = [];
let voiceTimer = null;
let voiceSeconds = 0;
let voiceBusy = false;
let voiceStarting = false;
let voiceFace = null; // 这次录音服务哪一面（null = 主栏，否则是分屏 pane）

function voiceMicEl(face) {
  return face ? face.el.querySelector('[data-role="voice"]') : voiceBtn;
}
function voiceReset(keepBusy = false) {
  if (voiceTimer) { clearInterval(voiceTimer); voiceTimer = null; }
  voiceSeconds = 0;
  if (!keepBusy) { voiceBusy = false; voiceStarting = false; }
  const btn = voiceMicEl(voiceFace);
  if (btn) {
    btn.classList.remove("recording", "busy");
    btn.title = "语音输入：点击开始录音，再点一下结束并转成文字";
  }
  voiceFace = null;
}

async function voiceStart(face) {
  if (voiceBusy || voiceStarting) return;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    addNotice("当前环境不支持录音（需要较新的浏览器内核）");
    return;
  }
  voiceStarting = true;
  voiceFace = face || null;
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    voiceStarting = false;
    voiceFace = null;
    const hint = e && e.name === "NotAllowedError"
      ? "麦克风权限被拒绝：在系统设置  隐私与安全  麦克风里允许桌面应用访问"
      : "麦克风不可用：" + (e && e.message ? e.message : e);
    addNotice(hint);
    return;
  }
  let mime = "audio/webm;codecs=opus";
  try {
    if (!MediaRecorder.isTypeSupported(mime)) {
      mime = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
    }
  } catch (e) { mime = ""; }
  voiceChunks = [];
  try {
    voiceRecorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
  } catch (e) {
    voiceStarting = false;
    voiceFace = null;
    addNotice("无法开始录音：" + (e && e.message ? e.message : e));
    stream.getTracks().forEach((t) => t.stop());
    return;
  }
  voiceStarting = false;
  voiceRecorder.ondataavailable = (e) => {
    if (e.data && e.data.size) voiceChunks.push(e.data);
  };
  voiceRecorder.onstop = () => {
    stream.getTracks().forEach((t) => t.stop());
    voiceUpload(voiceRecorder ? voiceRecorder.mimeType : mime);
  };
  voiceRecorder.start();
  voiceSeconds = 0;
  voiceBusy = true;
  const mic = voiceMicEl(voiceFace);
  if (mic) mic.classList.add("recording");
  if (mic) mic.title = "正在录音：点击结束并转成文字";
  const tick = () => {
    voiceSeconds += 1;
    if (mic) mic.title = `正在录音 ${voiceSeconds}s：点击结束并转成文字`;
    if (voiceSeconds >= 120) voiceStop(); // 兜底上限，防止忘停
  };
  voiceTimer = setInterval(tick, 1000);
}

function voiceStop() {
  if (voiceTimer) { clearInterval(voiceTimer); voiceTimer = null; }
  try {
    if (voiceRecorder && voiceRecorder.state !== "inactive") voiceRecorder.stop();
  } catch (e) { /* 已停 */ }
}

async function voiceUpload(mime) {
  if (!voiceChunks.length) {
    voiceReset();
    addNotice("没有录到声音（可能麦克风静音），再试一次");
    return;
  }
  const blob = new Blob(voiceChunks, { type: mime || "audio/webm" });
  voiceChunks = [];
  const micEl = voiceMicEl(voiceFace);
  if (micEl) micEl.classList.remove("recording");
  if (micEl) micEl.classList.add("busy");
  if (micEl) micEl.title = "正在识别…";
  try {
    const buf = await blob.arrayBuffer();
    let bin = "";
    const bytes = new Uint8Array(buf);
    const CHUNK = 0x8000;
    for (let i = 0; i < bytes.length; i += CHUNK) {
      bin += String.fromCharCode.apply(null, bytes.subarray(i, i + CHUNK));
    }
    const audio = btoa(bin);
    const r = await request("speech.transcribe", { audio, mime: blob.type });
    const input = faceInputEl(voiceFace);
    const text = (r.text || "").trim();
    if (text) {
      input.value = input.value ? input.value.replace(/\s*$/, " ") + text : text;
      input.focus();
      input.setSelectionRange(input.value.length, input.value.length);
      input.dispatchEvent(new Event("input"));
      autoGrowInput(input);
      addNotice("已转成文字（" + r.provider + "）");
    } else {
      addNotice("没有识别到文字，再试一次");
    }
  } catch (e) {
    addNotice("语音识别失败：" + (e && e.message ? e.message : e));
  } finally {
    voiceReset();
  }
}

if (voiceBtn) {
  voiceBtn.onclick = () => {
    if (voiceBusy) {
      if (voiceRecorder && voiceRecorder.state === "recording") {
        voiceStop();
      } else {
        addNotice("正在识别上一条录音，稍等一下…");
      }
      return;
    }
    voiceStart();
  };
}
