const serverStatus = document.getElementById("server-status");

fetch("/api/ping")
  .then((response) => response.json())
  .then((data) => {
    serverStatus.textContent = `서버 연결: ${data.status}`;
  })
  .catch(() => {
    serverStatus.textContent = "서버에 연결하지 못했습니다.";
  });
