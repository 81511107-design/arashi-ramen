(() => {
  const toastEl = document.getElementById('toast');
  function showToast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add('is-show');
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => toastEl.classList.remove('is-show'), 2500);
  }

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function formatTwd(num) {
    return `NT$ ${Number(num || 0).toLocaleString('zh-TW')}`;
  }

  function updateNavPrintBadge(count) {
    const badge = document.getElementById('navPendingPrintBadge');
    if (!badge) return;
    if (count > 0) {
      badge.textContent = count;
      badge.classList.remove('hidden');
    } else {
      badge.classList.add('hidden');
    }
  }

  // Web Audio 清脆叮咚提示音（不依賴外部音檔）
  function playNewOrderChime() {
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      const now = ctx.currentTime;
      [660, 880].forEach((freq, i) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(freq, now + i * 0.14);
        gain.gain.setValueAtTime(0.001, now + i * 0.14);
        gain.gain.exponentialRampToValueAtTime(0.18, now + i * 0.14 + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.001, now + i * 0.14 + 0.35);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now + i * 0.14);
        osc.stop(now + i * 0.14 + 0.38);
      });
    } catch {}
  }

  // ===== 1. 訂單看板 =====
  window.initOrdersDashboard = () => {
    const listEl = document.getElementById('ordersList');
    const datePicker = document.getElementById('orderDatePicker');
    const soundBtn = document.getElementById('soundToggleBtn');
    const demoBtn = document.getElementById('demoOrderBtn');
    const refreshBtn = document.getElementById('refreshOrdersBtn');

    let filter = 'all';
    let soundOn = true;
    let knownOrderIds = null;
    let lastOrders = [];

    const statusLabel = { new: '新訂單', preparing: '製作中', completed: '已完成', cancelled: '已取消' };
    const payLabel = { unpaid: '未結帳', paid: '已付款', refunded: '已退款' };

    soundBtn?.addEventListener('click', () => {
      soundOn = !soundOn;
      soundBtn.textContent = soundOn ? '🔔 提示音：開' : '🔕 提示音：關';
    });

    document.querySelectorAll('#orderFilterTabs .filter-tab').forEach((tab) => {
      tab.addEventListener('click', () => {
        document.querySelectorAll('#orderFilterTabs .filter-tab').forEach((t) => t.classList.remove('is-active'));
        tab.classList.add('is-active');
        filter = tab.dataset.filter;
        renderOrders(lastOrders);
      });
    });

    function renderOrders(orders) {
      const filtered = orders.filter((o) => {
        if (filter === 'all') return true;
        if (filter === 'unpaid') return o.payment_status === 'unpaid' && o.order_status !== 'cancelled';
        return o.order_status === filter;
      });

      if (filtered.length === 0) {
        listEl.innerHTML = '<div class="empty-state">目前沒有符合條件的訂單。可點右上角「+ 產生測試單」快速體驗！</div>';
        return;
      }

      listEl.innerHTML = filtered.map((o) => {
        const itemsHtml = o.items.map((it) => `
          <li>
            <strong>${escapeHtml(it.name)} × ${it.quantity}</strong>
            ${it.options_text ? `<small>${escapeHtml(it.options_text)}</small>` : ''}
            ${it.item_note ? `<small>備註：${escapeHtml(it.item_note)}</small>` : ''}
          </li>
        `).join('');

        return `
          <article class="order-card order-card--${o.order_status}">
            <div class="order-card__head">
              <div>
                <span class="order-card__code">${escapeHtml(o.daily_code)}</span>
                <span class="order-card__table">桌 ${escapeHtml(o.table_code)}</span>
              </div>
              <div style="display:flex;gap:5px;align-items:center;">
                <span class="badge badge--${o.order_status}">${statusLabel[o.order_status] || o.order_status}</span>
                <span class="badge badge--${o.payment_status}">${payLabel[o.payment_status] || o.payment_status}</span>
              </div>
            </div>
            <div class="muted">${escapeHtml(o.created_full_display)}</div>
            <ul class="order-card__items">${itemsHtml}</ul>
            ${o.note ? `<div class="order-card__note"><strong>整單備註：</strong>${escapeHtml(o.note)}</div>` : ''}
            <div class="order-card__foot">
              <span class="order-card__total">${formatTwd(o.total_twd)}</span>
              <div class="order-card__actions">
                ${o.order_status === 'new' ? `<button class="btn btn--outline btn--sm js-act" data-id="${o.id}" data-status="preparing">開始製作</button>` : ''}
                ${o.order_status === 'preparing' ? `<button class="btn btn--success btn--sm js-act" data-id="${o.id}" data-status="completed">標記完成</button>` : ''}
                ${o.payment_status === 'unpaid' && o.order_status !== 'cancelled' ? `<button class="btn btn--primary btn--sm js-pay" data-id="${o.id}" data-pay="paid">已收款</button>` : ''}
                <button class="btn btn--outline btn--sm js-reprint" data-id="${o.id}" data-type="kitchen">補印廚房</button>
                <button class="btn btn--outline btn--sm js-reprint" data-id="${o.id}" data-type="receipt">補印憑單</button>
                ${o.order_status !== 'cancelled' && o.order_status !== 'completed' ? `<button class="btn btn--danger-outline btn--sm js-act" data-id="${o.id}" data-status="cancelled">取消</button>` : ''}
              </div>
            </div>
          </article>`;
      }).join('');

      listEl.querySelectorAll('.js-act').forEach((btn) => {
        btn.addEventListener('click', () => patchOrder(btn.dataset.id, { order_status: btn.dataset.status }));
      });
      listEl.querySelectorAll('.js-pay').forEach((btn) => {
        btn.addEventListener('click', () => patchOrder(btn.dataset.id, { payment_status: btn.dataset.pay }));
      });
      listEl.querySelectorAll('.js-reprint').forEach((btn) => {
        btn.addEventListener('click', () => reprintOrder(btn.dataset.id, btn.dataset.type));
      });
    }

    async function patchOrder(id, payload) {
      const res = await fetch(`/api/admin/orders/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        showToast('訂單狀態已更新');
        fetchOrders();
      } else {
        showToast('更新失敗');
      }
    }

    async function reprintOrder(id, jobType) {
      const res = await fetch(`/api/admin/orders/${id}/reprint`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ job_type: jobType }),
      });
      if (res.ok) {
        showToast(`已送出補印（${jobType === 'receipt' ? '顧客憑單' : '廚房單'}）至出單佇列`);
        fetchOrders();
      }
    }

    async function fetchOrders() {
      try {
        const d = datePicker.value;
        const res = await fetch(`/api/admin/orders?date=${encodeURIComponent(d)}`);
        if (res.status === 401) { window.location.href = '/admin/login'; return; }
        const data = await res.json();
        const s = data.summary;

        document.getElementById('kpiTotal').textContent = s.total_orders;
        document.getElementById('kpiActive').textContent = s.new_count + s.preparing_count;
        document.getElementById('kpiUnpaid').textContent = s.unpaid_count;
        document.getElementById('kpiRevenue').textContent = formatTwd(s.revenue_twd);
        document.getElementById('kpiPendingPrint').textContent = s.pending_print_count;
        updateNavPrintBadge(s.pending_print_count);

        const nextIds = new Set(data.orders.map((o) => o.id));
        if (knownOrderIds !== null) {
          const hasNew = data.orders.some((o) => !knownOrderIds.has(o.id));
          if (hasNew && soundOn) {
            playNewOrderChime();
            showToast('收到新訂單！');
          }
        }
        knownOrderIds = nextIds;
        lastOrders = data.orders;
        renderOrders(lastOrders);
      } catch {}
    }

    datePicker?.addEventListener('change', () => { knownOrderIds = null; fetchOrders(); });
    refreshBtn?.addEventListener('click', fetchOrders);
    demoBtn?.addEventListener('click', async () => {
      demoBtn.disabled = true;
      const res = await fetch('/api/admin/demo-order', { method: 'POST' });
      demoBtn.disabled = false;
      if (res.ok) {
        showToast('已產生測試訂單並送入出單佇列！');
        fetchOrders();
      } else {
        showToast('產生測試單失敗');
      }
    });

    fetchOrders();
    setInterval(fetchOrders, 5000);
  };

  // ===== 2. 模擬出單機佇列 =====
  window.initPrintQueue = () => {
    const listEl = document.getElementById('printJobsList');
    const refreshBtn = document.getElementById('refreshPrintBtn');
    let statusFilter = 'pending';

    const typeLabel = { kitchen: '廚房製作單', receipt: '顧客憑單' };
    const statusLabel = { pending: '待列印', printed: '已列印', failed: '列印失敗' };

    document.querySelectorAll('#printFilterTabs .filter-tab').forEach((tab) => {
      tab.addEventListener('click', () => {
        document.querySelectorAll('#printFilterTabs .filter-tab').forEach((t) => t.classList.remove('is-active'));
        tab.classList.add('is-active');
        statusFilter = tab.dataset.status;
        fetchJobs();
      });
    });

    async function updateJobStatus(id, newStatus) {
      const res = await fetch(`/api/admin/print-jobs/${id}/status`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: newStatus }),
      });
      if (res.ok) {
        showToast(`任務 #${id} 已設為「${statusLabel[newStatus]}」`);
        fetchJobs();
      }
    }

    async function fetchJobs() {
      const qs = statusFilter === 'all' ? '' : `?status=${encodeURIComponent(statusFilter)}`;
      const res = await fetch(`/api/admin/print-jobs${qs}`);
      if (res.status === 401) { window.location.href = '/admin/login'; return; }
      const data = await res.json();

      document.getElementById('countPending').textContent = data.counts.pending;
      document.getElementById('countPrinted').textContent = data.counts.printed;
      document.getElementById('countFailed').textContent = data.counts.failed;
      updateNavPrintBadge(data.counts.pending);

      if (data.jobs.length === 0) {
        listEl.innerHTML = '<div class="empty-state">此分類目前沒有列印任務。</div>';
        return;
      }

      listEl.innerHTML = data.jobs.map((job) => `
        <div class="ticket-wrap">
          <div class="ticket-meta">
            <span><strong>#${job.id}</strong> · ${typeLabel[job.job_type] || job.job_type}（${escapeHtml(job.daily_code)}）</span>
            <span class="badge badge--${job.status}">${statusLabel[job.status]}</span>
          </div>
          <pre class="thermal-paper">${escapeHtml(job.payload_text)}</pre>
          ${job.last_error ? `<div class="muted" style="color:var(--accent);">錯誤：${escapeHtml(job.last_error)}</div>` : ''}
          <div class="ticket-actions">
            ${job.status !== 'printed' ? `<button class="btn btn--success btn--sm js-job" data-id="${job.id}" data-status="printed">✓ 模擬出紙成功</button>` : ''}
            ${job.status === 'pending' ? `<button class="btn btn--danger-outline btn--sm js-job" data-id="${job.id}" data-status="failed">模擬失敗</button>` : ''}
            ${job.status !== 'pending' ? `<button class="btn btn--outline btn--sm js-job" data-id="${job.id}" data-status="pending">重排待印</button>` : ''}
          </div>
        </div>
      `).join('');

      listEl.querySelectorAll('.js-job').forEach((btn) => {
        btn.addEventListener('click', () => updateJobStatus(btn.dataset.id, btn.dataset.status));
      });
    }

    refreshBtn?.addEventListener('click', fetchJobs);
    fetchJobs();
    setInterval(fetchJobs, 5000);
  };

  // ===== 3. 菜單售完管理 =====
  window.initMenuManage = () => {
    document.querySelectorAll('.js-sold-out-toggle').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const id = btn.dataset.itemId;
        const nextSoldOut = btn.dataset.soldOut !== 'true';
        const res = await fetch(`/api/admin/menu-items/${id}/sold-out`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ is_sold_out: nextSoldOut }),
        });
        if (!res.ok) { showToast('更新失敗'); return; }
        const data = await res.json();
        btn.dataset.soldOut = String(data.is_sold_out);
        btn.textContent = data.is_sold_out ? '恢復供應' : '設為售完';
        btn.classList.toggle('btn--success', data.is_sold_out);
        btn.classList.toggle('btn--danger-outline', !data.is_sold_out);
        btn.closest('.menu-manage-row')?.classList.toggle('is-sold-out', data.is_sold_out);
        showToast(data.is_sold_out ? '已設為售完' : '已恢復供應');
      });
    });
  };
})();
