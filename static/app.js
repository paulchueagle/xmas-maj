(function () {
  const EVENT_TARGET = new Date("2026-12-25T20:00:00+08:00").getTime();

  const countdownEl = document.getElementById("countdown-text");
  const heroCapEl = document.getElementById("hero-cap-text");
  const capacityCountEl = document.getElementById("capacity-count");
  const capacityNoteEl = document.getElementById("capacity-note");
  const capacityProgressEl = document.getElementById("capacity-progress");

  const form = document.getElementById("register-form");
  const submitBtn = document.getElementById("submit-btn");
  const errorBox = document.getElementById("form-error");
  const successBox = document.getElementById("success-panel");

  function escapeHtml(text) {
    return String(text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function updateCountdown() {
    const diff = EVENT_TARGET - Date.now();
    if (diff <= 0) {
      countdownEl.textContent = "賽事已開打或進行中！";
      return;
    }
    const days = Math.floor(diff / 86400000);
    const hours = Math.floor((diff % 86400000) / 3600000);
    const mins = Math.floor((diff % 3600000) / 60000);
    const secs = Math.floor((diff % 60000) / 1000);
    countdownEl.textContent = `${days} 天 ${String(hours).padStart(2, "0")} 時 ${String(mins).padStart(2, "0")} 分 ${String(secs).padStart(2, "0")} 秒`;
  }

  function applyStatus(status) {
    const maxPlayers = status.max_players || 64;
    const confirmed = status.confirmed_count || 0;
    const waitlist = status.waitlist_count || 0;
    const remaining = Math.max(0, maxPlayers - confirmed);
    const pct = Math.min(100, Math.round((confirmed / maxPlayers) * 100));

    heroCapEl.textContent = `${maxPlayers} 人正取（額滿自動候補）`;
    capacityCountEl.textContent = `已報名 ${confirmed} / ${maxPlayers} 位正取`;
    capacityProgressEl.style.width = `${pct}%`;

    if (remaining > 0) {
      capacityNoteEl.textContent = `尚餘 ${remaining} 個正取名額` + (waitlist > 0 ? `（候補 ${waitlist} 人）` : "");
      submitBtn.textContent = "🎁 送出聖誕賽報名";
    } else {
      capacityNoteEl.textContent = `正取已額滿，目前候補 ${waitlist} 人（送出將自動排入候補）`;
      submitBtn.textContent = "📝 加入候補名單";
    }
  }

  async function fetchStatus() {
    try {
      const res = await fetch("/api/status", { cache: "no-store" });
      if (!res.ok) return;
      const data = await res.json();
      applyStatus(data);
    } catch (_) {
      capacityNoteEl.textContent = "無法連線取得即時名額";
    }
  }

  function showError(msg) {
    errorBox.textContent = msg;
    errorBox.classList.remove("hidden");
  }

  function clearError() {
    errorBox.textContent = "";
    errorBox.classList.add("hidden");
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearError();
    successBox.classList.add("hidden");

    const nickname = document.getElementById("mahjong_nickname").value.trim();
    const mahjongId = document.getElementById("mahjong_id").value.replace(/\s+/g, "");
    const discordId = document.getElementById("discord_id").value.trim();
    const rank = document.getElementById("rank").value;

    if (!nickname) {
      showError("請填寫您的雀魂暱稱。");
      return;
    }
    if (!/^\d{5,12}$/.test(mahjongId)) {
      showError("雀魂好友 ID 需為 5 到 12 位純數字。");
      return;
    }
    if (discordId.length < 2) {
      showError("請填寫正確的 Discord ID。");
      return;
    }
    if (!rank) {
      showError("請選擇您的雀魂段位。");
      return;
    }

    submitBtn.disabled = true;
    const prevText = submitBtn.textContent;
    submitBtn.textContent = "送出中...";

    try {
      const res = await fetch("/api/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mahjong_nickname: nickname,
          mahjong_id: mahjongId,
          discord_id: discordId,
          rank: rank,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        showError(data.error || "報名失敗，請稍後再試。");
        return;
      }

      if (data.counts) {
        applyStatus(data.counts);
      } else {
        fetchStatus();
      }

      const isConfirmed = data.status === "confirmed";
      successBox.className = `alert ${isConfirmed ? "alert-success" : "alert-waitlist"}`;
      successBox.innerHTML = `
        <strong>${isConfirmed ? "🎉 報名成功！您已取得正取資格" : "⏳ 已排入候補名單"}</strong>
        <ul class="summary-list">
          <li>順序編號：<strong>${isConfirmed ? `正取第 ${data.position} 順位` : `候補第 ${data.position} 順位`}</strong></li>
          <li>雀魂暱稱：${escapeHtml(data.mahjong_nickname)}（${escapeHtml(data.rank)}）</li>
          <li>雀魂 ID：<code>${escapeHtml(data.mahjong_id)}</code></li>
          <li>Discord ID：<code>${escapeHtml(data.discord_id)}</code></li>
        </ul>
        <p style="margin: 10px 0 0;">
          提醒：請於 <strong>12/25（五）19:45 前</strong>至 Discord 群組報到，主辦方會依此份名單進行分桌與發送房號！
        </p>
      `;
      successBox.classList.remove("hidden");
      form.reset();
    } catch (_) {
      showError("網路連線異常，請確認伺服器是否正常運作後再試一次。");
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = prevText;
      fetchStatus();
    }
  });

  function startSnow() {
    const canvas = document.getElementById("snow-canvas");
    if (!canvas || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      return;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let width = (canvas.width = window.innerWidth);
    let height = (canvas.height = window.innerHeight);

    const flakes = Array.from({ length: 42 }, () => ({
      x: Math.random() * width,
      y: Math.random() * height,
      r: Math.random() * 2.4 + 1,
      vy: Math.random() * 0.7 + 0.35,
      vx: (Math.random() - 0.5) * 0.45,
      alpha: Math.random() * 0.45 + 0.2,
    }));

    window.addEventListener("resize", () => {
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
    });

    function tick() {
      ctx.clearRect(0, 0, width, height);
      for (const f of flakes) {
        f.y += f.vy;
        f.x += f.vx;
        if (f.y > height + 5) {
          f.y = -5;
          f.x = Math.random() * width;
        }
        if (f.x > width + 5) f.x = -5;
        if (f.x < -5) f.x = width + 5;
        ctx.beginPath();
        ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(255, 250, 240, ${f.alpha})`;
        ctx.fill();
      }
      requestAnimationFrame(tick);
    }
    tick();
  }

  updateCountdown();
  setInterval(updateCountdown, 1000);
  fetchStatus();
  setInterval(fetchStatus, 15000);
  startSnow();
})();
