document.getElementById("uploadForm").addEventListener("submit", async (e) => {
  e.preventDefault();

  const fileInput = document.getElementById("fileInput");
  const status = document.getElementById("status");
  const downloadLink = document.getElementById("downloadLink");

  if (!fileInput.files.length) {
    status.textContent = "Please select a file.";
    return;
  }

  const formData = new FormData();
  formData.append("file", fileInput.files[0]);

  status.textContent = "Converting...";
  downloadLink.style.display = "none";

  try {
    const res = await fetch("/upload", {
      method: "POST",
      body: formData
    });

    const data = await res.json();

    if (res.ok) {
      status.textContent = "Conversion successful!";
      downloadLink.href = data.download_url;
      downloadLink.style.display = "block";
    } else {
      status.textContent = "Error: " + data.error;
    }
  } catch (err) {
    status.textContent = "An error occurred.";
  }
});
