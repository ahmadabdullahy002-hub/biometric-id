(() => {
  const target = document.getElementById("reader");
  const tokenInput = document.getElementById("token");
  const message = document.getElementById("scan-message");
  if (!target || typeof Html5Qrcode === "undefined") {
    if (message) message.textContent = "Scanner library could not load. You can paste the QR token manually.";
    return;
  }
  const scanner = new Html5Qrcode("reader");
  Html5Qrcode.getCameras().then(cameras => {
    if (!cameras || cameras.length === 0) {
      message.textContent = "No camera was found. You can paste the QR token manually.";
      return;
    }
    const camera = cameras.find(c => /back|rear|environment/i.test(c.label)) || cameras[0];
    scanner.start(camera.id, { fps: 10, qrbox: { width: 230, height: 230 } },
      decodedText => {
        tokenInput.value = decodedText;
        message.textContent = "QR code captured. Select Verify student.";
        scanner.stop().catch(() => {});
      },
      () => {}
    ).catch(error => {
      message.textContent = "Could not start camera. Check browser permission and use HTTPS or localhost. " + error;
    });
  }).catch(() => {
    message.textContent = "Camera access is unavailable. Check permissions or enter the token manually.";
  });
})();
