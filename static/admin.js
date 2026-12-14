(function () {
  const loginView = document.getElementById("login-view");
  const dashboardView = document.getElementById("dashboard-view");
  const logoutBtn = document.getElementById("logout-btn");

  const loginForm = document.getElementById("login-form");
  const passwordInput = document.getElementById("admin-password");
  const loginBtn = document.getElementById("login-btn");
  const loginError = document.getElementById("login-error");

  const kpiConfirmed = document.getElementById("kpi-confirmed");
  const kpiWaitlist = document.getElementById("kpi-waitlist");
  const kpiRemaining = document.getElementById("kpi-remaining");
  const kpiRanks = document.getElementById("kpi-ranks");

  const searchInput = document.getElementById("search-input");
  const statusFilter = document.getElementById("status-filter");
  const rankFilter = document.getElementById("rank-filter");
  const refreshBtn = document.getElementById("refresh-btn");
  const tbody = document.getElementById("registrations-tbody");
  const adminAlert = document.getElementById("admin-alert");

  const genRandomBtn = document.getElementById("gen-random-btn");
  const genBalancedBtn = document.getElementById("gen-balanced-btn");
  const copyDiscordBtn = document.getElementById("copy-discord-btn");
  const tablesMeta = document.getElementById("tables-meta");
  const tablesContainer = document.getElementById("tables-container");
  const toastEl = document.getElementById("toast");

  let allRegistrations = [];
  let latestDiscordText = "";
  let toastTimer = null;

  function escapeHtml(text) {
    return String(text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showToast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.remove("hidden");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      toastEl.classList.add("hidden");
    }, 2400);
  }

  function showAdminAlert(msg, type = "success") {
    adminAlert.className = `alert ${type === "error" ? "alert-error" : "alert-success"}`;
    adminAlert.textContent = msg;
    adminAlert.classList.remove("hidden");
  }

  function clearAdminAlert() {
    adminAlert.classList.add("hidden");
    adminAlert.textContent = "";
  }

  async function copyText(value, label) {
    try {
      await navigator.clipboard.writeText(value);
      showToast(`已複製 ${label}：${value}`);
    } catch (_) {
      showToast("無法自動複製，請手動選取文字複製");
    }
  }

  function formatTime(isoStr) {
    if (!isoStr) return "";
    return isoStr.replace("T", " ").replace("+08:00", "");
  }

  function renderKPIs(data) {
    kpiConfirmed.textContent = `${data.confirmed_count} / ${data.max_players}`;
    kpiWaitlist.textContent = String(data.waitlist_count);
    kpiRemaining.textContent = String(data.remaining_seats);

    const breakdown = data.rank_breakdown || {};
    kpiRanks.innerHTML = Object.entries(breakdown)
      .map(([rank, count]) => `<span class="rank-chip">${escapeHtml(rank)}：${count}</span>`)
      .join("");
  }

  function renderTable() {
    const query = searchInput.value.trim().toLowerCase();
    const statusVal = statusFilter.value;
    const rankVal = rankFilter.value;

    const filtered = allRegistrations.filter((item) => {
      if (statusVal !== "all" && item.status !== statusVal) return false;
      if (rankVal !== "all" && item.rank !== rankVal) return false;
      if (!query) return true;
      return (
        item.mahjong_nickname.toLowerCase().includes(query) ||
        item.mahjong_id.toLowerCase().includes(query) ||
        item.discord_id.toLowerCase().includes(query)
      );
    });

    if (filtered.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" style="text-align:center;color:var(--muted);">目前沒有符合條件的報名資料</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered
      .map((item, idx) => {
        const isConfirmed = item.status === "confirmed";
        const statusBadge = isConfirmed
          ? `<span class="badge badge-confirmed">正取</span>`
          : `<span class="badge badge-waitlist">候補</span>`;
        const toggleLabel = isConfirmed ? "移至候補" : "遞補為正取";
        const nextStatus = isConfirmed ? "waitlist" : "confirmed";

        return `
          <tr data-id="${item.id}">
            <td>#${idx + 1}</td>
            <td>${statusBadge}</td>
            <td><strong>${escapeHtml(item.mahjong_nickname)}</strong></td>
            <td>
              <span class="mono-cell">
                <span>${escapeHtml(item.mahjong_id)}</span>
                <button type="button" class="copy-btn" data-copy="${escapeHtml(item.mahjong_id)}" data-label="雀魂 ID">複製</button>
              </span>
            </td>
            <td>
              <span class="mono-cell">
                <span>${escapeHtml(item.discord_id)}</span>
                <button type="button" class="copy-btn" data-copy="${escapeHtml(item.discord_id)}" data-label="Discord ID">複製</button>
              </span>
            </td>
            <td><span class="badge badge-rank">${escapeHtml(item.rank)}</span></td>
            <td>${escapeHtml(formatTime(item.created_at))}</td>
            <td>
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                <button type="button" class="btn btn-secondary btn-sm action-toggle" data-id="${item.id}" data-next="${nextStatus}">
                  ${toggleLabel}
                </button>
                <button type="button" class="btn btn-danger btn-sm action-delete" data-id="${item.id}" data-name="${escapeHtml(item.mahjong_nickname)}" data-status="${item.status}">
                  刪除
                </button>
              </div>
            </td>
          </tr>
        `;
      })
      .join("");
  }

  function renderTablesAssignment(assignment) {
    if (!assignment || !assignment.tables || assignment.tables.length === 0) {
      tablesContainer.innerHTML = "";
      latestDiscordText = assignment && assignment.discord_text ? assignment.discord_text : "";
      copyDiscordBtn.classList.add("hidden");
      tablesMeta.textContent = "目前尚無已產生之分桌結果，點擊右側按鈕即可產生。";
      return;
    }

    const modeName = assignment.mode === "balanced" ? "段位均衡分桌" : "完全隨機分桌";
    tablesMeta.textContent = `最新分桌：${modeName} · 共 ${assignment.player_count} 位正取 / ${assignment.table_count} 桌 · 產生時間：${formatTime(assignment.generated_at)}`;
    latestDiscordText = assignment.discord_text || "";
    copyDiscordBtn.classList.toggle("hidden", !latestDiscordText);

    tablesContainer.innerHTML = assignment.tables
      .map((table) => {
        const playersHtml = table.players
          .map(
            (p) => `
              <li>
                <span class="seat-wind">${escapeHtml(p.seat)}</span>
                <span style="flex:1;">
                  <strong>${escapeHtml(p.mahjong_nickname)}</strong>
                  <span style="color:var(--muted);font-size:0.8rem;">(${escapeHtml(p.rank)})</span><br />
                  <span style="color:var(--muted);font-size:0.78rem;">
                    ID: ${escapeHtml(p.mahjong_id)} · DC: ${escapeHtml(p.discord_id)}
                  </span>
                </span>
              </li>
            `
          )
          .join("");

        return `
          <div class="match-table-card">
            <h4>🀄 ${escapeHtml(table.table_name)}</h4>
            <ul class="match-seat-list">${playersHtml}</ul>
          </div>
        `;
      })
      .join("");
  }

  async function loadDashboard() {
    clearAdminAlert();
    try {
      const res = await fetch("/api/admin/registrations", { cache: "no-store" });
      if (res.status === 401) {
        showLoginView();
        return;
      }
      if (!res.ok) {
        showAdminAlert("讀取報名名單失敗，請重新整理。", "error");
        return;
      }
      const data = await res.json();
      allRegistrations = data.registrations || [];
      renderKPIs(data);
      renderTable();
      renderTablesAssignment(data.saved_tables);
    } catch (_) {
      showAdminAlert("網路連線異常，無法讀取名單。", "error");
    }
  }

  function showLoginView() {
    loginView.classList.remove("hidden");
    dashboardView.classList.add("hidden");
    logoutBtn.classList.add("hidden");
  }

  function showDashboardView() {
    loginView.classList.add("hidden");
    dashboardView.classList.remove("hidden");
    logoutBtn.classList.remove("hidden");
    loadDashboard();
  }

  async function checkSession() {
    try {
      const res = await fetch("/api/admin/me", { cache: "no-store" });
      const data = await res.json();
      if (data.authenticated) {
        showDashboardView();
      } else {
        showLoginView();
      }
    } catch (_) {
      showLoginView();
    }
  }

  loginForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    loginError.classList.add("hidden");
    loginBtn.disabled = true;
    try {
      const res = await fetch("/api/admin/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: passwordInput.value }),
      });
      const data = await res.json();
      if (!res.ok) {
        loginError.textContent = data.error || "登入失敗";
        loginError.classList.remove("hidden");
        return;
      }
      passwordInput.value = "";
      showDashboardView();
    } catch (_) {
      loginError.textContent = "連線失敗，請檢查伺服器狀態。";
      loginError.classList.remove("hidden");
    } finally {
      loginBtn.disabled = false;
    }
  });

  logoutBtn.addEventListener("click", async () => {
    await fetch("/api/admin/logout", { method: "POST" });
    showLoginView();
  });

  searchInput.addEventListener("input", renderTable);
  statusFilter.addEventListener("change", renderTable);
  rankFilter.addEventListener("change", renderTable);
  refreshBtn.addEventListener("click", loadDashboard);

  tbody.addEventListener("click", async (e) => {
    const copyBtn = e.target.closest(".copy-btn");
    if (copyBtn) {
      copyText(copyBtn.dataset.copy, copyBtn.dataset.label);
      return;
    }

    const toggleBtn = e.target.closest(".action-toggle");
    if (toggleBtn) {
      const id = toggleBtn.dataset.id;
      const nextStatus = toggleBtn.dataset.next;
      toggleBtn.disabled = true;
      try {
        const res = await fetch(`/api/admin/registrations/${id}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ status: nextStatus }),
        });
        const data = await res.json();
        if (!res.ok) {
          showAdminAlert(data.error || "更新狀態失敗", "error");
          return;
        }
        showToast(nextStatus === "confirmed" ? "已遞補為正取" : "已移至候補名單");
        await loadDashboard();
      } finally {
        toggleBtn.disabled = false;
      }
      return;
    }

    const deleteBtn = e.target.closest(".action-delete");
    if (deleteBtn) {
      const id = deleteBtn.dataset.id;
      const name = deleteBtn.dataset.name;
      const isConfirmed = deleteBtn.dataset.status === "confirmed";
      const msg = isConfirmed
        ? `確定要刪除正取選手「${name}」嗎？刪除後系統將自動把第一位候補遞補為正取。`
        : `確定要刪除候補選手「${name}」嗎？`;
      if (!window.confirm(msg)) return;

      deleteBtn.disabled = true;
      try {
        const res = await fetch(`/api/admin/registrations/${id}?auto_promote=true`, {
          method: "DELETE",
        });
        const data = await res.json();
        if (!res.ok) {
          showAdminAlert(data.error || "刪除失敗", "error");
          return;
        }
        await loadDashboard();
        if (data.promoted) {
          showAdminAlert(
            `已刪除「${name}」，並自動遞補候補選手「${data.promoted.mahjong_nickname}」（DC: ${data.promoted.discord_id}）為正取！`,
            "success"
          );
        } else {
          showToast(`已刪除「${name}」`);
        }
      } finally {
        deleteBtn.disabled = false;
      }
    }
  });

  async function generateTables(mode) {
    clearAdminAlert();
    genRandomBtn.disabled = true;
    genBalancedBtn.disabled = true;
    try {
      const res = await fetch("/api/admin/tables/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode }),
      });
      const data = await res.json();
      if (!res.ok) {
        showAdminAlert(data.error || "產生分桌失敗", "error");
        return;
      }
      renderTablesAssignment(data);
      showToast(mode === "balanced" ? "已產生段位均衡分桌" : "已產生完全隨機分桌");
    } catch (_) {
      showAdminAlert("產生分桌時發生網路錯誤", "error");
    } finally {
      genRandomBtn.disabled = false;
      genBalancedBtn.disabled = false;
    }
  }

  genRandomBtn.addEventListener("click", () => generateTables("random"));
  genBalancedBtn.addEventListener("click", () => generateTables("balanced"));

  copyDiscordBtn.addEventListener("click", () => {
    if (!latestDiscordText) return;
    copyText(latestDiscordText, "Discord 分桌公告");
  });

  checkSession();
})();
