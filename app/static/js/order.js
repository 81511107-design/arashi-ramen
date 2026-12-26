(() => {
  const menuDataEl = document.getElementById('menuDataJson');
  const configEl = document.getElementById('orderConfigJson');
  if (!menuDataEl || !configEl) return;

  const categories = JSON.parse(menuDataEl.textContent || '[]');
  const config = JSON.parse(configEl.textContent || '{}');
  const tableCode = config.tableCode || '';

  // 建立品項索引
  const itemMap = new Map();
  categories.forEach((cat) => cat.items.forEach((item) => itemMap.set(item.id, item)));

  const CART_KEY = `arashi_cart_${tableCode || 'none'}`;
  let cart = loadCart();
  let activeItem = null;
  let modalQty = 1;
  let idempotencyKey = generateKey();
  let submitting = false;

  // DOM
  const toastEl = document.getElementById('toast');
  const cartBar = document.getElementById('cartBar');
  const cartCountBadge = document.getElementById('cartCountBadge');
  const cartTotalBar = document.getElementById('cartTotalBar');
  const itemModal = document.getElementById('itemModal');
  const itemModalTitle = document.getElementById('itemModalTitle');
  const itemModalDesc = document.getElementById('itemModalDesc');
  const itemModalBody = document.getElementById('itemModalBody');
  const modalQtyValue = document.getElementById('modalQtyValue');
  const modalPricePreview = document.getElementById('modalPricePreview');
  const cartModal = document.getElementById('cartModal');
  const cartItemsList = document.getElementById('cartItemsList');
  const cartSummaryTotal = document.getElementById('cartSummaryTotal');
  const orderNoteInput = document.getElementById('orderNoteInput');
  const submitOrderBtn = document.getElementById('submitOrderBtn');
  const tableModal = document.getElementById('tableModal');

  function generateKey() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return `ord-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
  }

  function showToast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add('is-show');
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => toastEl.classList.remove('is-show'), 2400);
  }

  function loadCart() {
    try {
      const saved = JSON.parse(localStorage.getItem(CART_KEY) || '[]');
      return Array.isArray(saved) ? saved : [];
    } catch {
      return [];
    }
  }

  function saveCart() {
    try {
      localStorage.setItem(CART_KEY, JSON.stringify(cart));
    } catch {}
    // 購物車有異動才換新的 idempotencyKey，避免網路不穩重試重複出單
    idempotencyKey = generateKey();
    renderCartBar();
  }

  function formatTwd(num) {
    return `NT$ ${Number(num || 0).toLocaleString('zh-TW')}`;
  }

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function calcCartTotals() {
    let count = 0;
    let total = 0;
    cart.forEach((line) => {
      count += line.quantity;
      total += line.unitTotal * line.quantity;
    });
    return { count, total };
  }

  function renderCartBar() {
    const { count, total } = calcCartTotals();
    if (count > 0) {
      cartBar.classList.remove('hidden');
      cartCountBadge.textContent = count;
      cartTotalBar.textContent = formatTwd(total);
    } else {
      cartBar.classList.add('hidden');
    }
  }

  // ===== Modal Helpers =====
  function openModal(el) { el.classList.remove('hidden'); document.body.style.overflow = 'hidden'; }
  function closeModal(el) { el.classList.add('hidden'); document.body.style.overflow = ''; }

  document.querySelectorAll('[data-close-modal]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = document.getElementById(btn.dataset.closeModal);
      if (target) closeModal(target);
    });
  });

  document.querySelectorAll('.sheet-backdrop').forEach((backdrop) => {
    backdrop.addEventListener('click', (e) => {
      if (e.target === backdrop) {
        // 還沒選桌號時不允許關掉桌號視窗
        if (backdrop.id === 'tableModal' && !tableCode) return;
        closeModal(backdrop);
      }
    });
  });

  document.getElementById('tableBadgeBtn')?.addEventListener('click', () => openModal(tableModal));
  if (!tableCode) {
    openModal(tableModal);
  }

  // ===== Category Scroll Spy =====
  const catTabs = Array.from(document.querySelectorAll('.cat-tab'));
  catTabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      catTabs.forEach((t) => t.classList.remove('is-active'));
      tab.classList.add('is-active');
    });
  });

  // ===== Open Dish Customization Modal =====
  document.querySelectorAll('.dish-card').forEach((card) => {
    const handler = () => {
      const id = Number(card.dataset.itemId);
      const item = itemMap.get(id);
      if (!item || item.is_sold_out) {
        showToast('此餐點今日已售完');
        return;
      }
      openItemModal(item);
    };
    card.addEventListener('click', handler);
    card.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        handler();
      }
    });
  });

  function openItemModal(item) {
    activeItem = item;
    modalQty = 1;
    itemModalTitle.textContent = item.name;
    itemModalDesc.textContent = item.description || '';
    modalQtyValue.textContent = '1';

    let html = '';
    item.option_groups.forEach((grp) => {
      const inputType = grp.select_type === 'multi' ? 'checkbox' : 'radio';
      const badge = grp.is_required ? '<span class="opt-badge opt-badge--req">必選</span>' : '<span class="opt-badge">選填</span>';
      html += `<div class="opt-group" data-group-id="${grp.id}" data-required="${grp.is_required ? '1' : '0'}" data-group-name="${escapeHtml(grp.name)}">`;
      html += `<div class="opt-group__head"><h3>${escapeHtml(grp.name)}</h3>${badge}</div>`;
      html += `<div class="opt-pills">`;
      grp.choices.forEach((c, idx) => {
        const shouldCheck = grp.select_type === 'single' && (c.is_default || (grp.is_required && idx === 0 && !grp.choices.some((x) => x.is_default)));
        const extraHtml = c.extra_price_twd > 0 ? `<span class="opt-pill__extra">+$${c.extra_price_twd}</span>` : '';
        html += `
          <label class="opt-pill ${shouldCheck ? 'is-checked' : ''}">
            <input type="${inputType}" name="grp-${grp.id}" value="${c.id}" data-name="${escapeHtml(c.name)}" data-extra="${c.extra_price_twd}" ${shouldCheck ? 'checked' : ''} />
            <span>${escapeHtml(c.name)}</span>${extraHtml}
          </label>`;
      });
      html += `</div></div>`;
    });

    html += `
      <div class="field-group">
        <label for="itemNoteInput">單品備註（選填）</label>
        <input id="itemNoteInput" type="text" maxlength="200" placeholder="例如：少油、不加豆芽..." />
      </div>`;

    itemModalBody.innerHTML = html;

    // 綁定選取高亮與即時金額試算
    itemModalBody.querySelectorAll('.opt-pill input').forEach((input) => {
      input.addEventListener('change', () => {
        if (input.type === 'radio') {
          itemModalBody.querySelectorAll(`input[name="${input.name}"]`).forEach((sibling) => {
            sibling.closest('.opt-pill').classList.toggle('is-checked', sibling.checked);
          });
        } else {
          input.closest('.opt-pill').classList.toggle('is-checked', input.checked);
        }
        updateModalPrice();
      });
    });

    updateModalPrice();
    openModal(itemModal);
  }

  function collectModalSelection() {
    const choiceIds = [];
    const labels = [];
    let extra = 0;
    itemModalBody.querySelectorAll('.opt-pill input:checked').forEach((inp) => {
      choiceIds.push(Number(inp.value));
      const ex = Number(inp.dataset.extra || 0);
      extra += ex;
      labels.push(ex > 0 ? `${inp.dataset.name}(+$${ex})` : inp.dataset.name);
    });
    const note = (document.getElementById('itemNoteInput')?.value || '').trim();
    return { choiceIds, labels, extra, note };
  }

  function updateModalPrice() {
    if (!activeItem) return;
    const { extra } = collectModalSelection();
    modalPricePreview.textContent = formatTwd((activeItem.price_twd + extra) * modalQty);
  }

  document.getElementById('modalQtyMinus').addEventListener('click', () => {
    if (modalQty > 1) { modalQty -= 1; modalQtyValue.textContent = String(modalQty); updateModalPrice(); }
  });
  document.getElementById('modalQtyPlus').addEventListener('click', () => {
    if (modalQty < 20) { modalQty += 1; modalQtyValue.textContent = String(modalQty); updateModalPrice(); }
  });

  document.getElementById('addToCartBtn').addEventListener('click', () => {
    if (!activeItem) return;

    // 前端必選檢查（後端會再驗證一次）
    for (const grpEl of itemModalBody.querySelectorAll('.opt-group[data-required="1"]')) {
      if (!grpEl.querySelector('input:checked')) {
        showToast(`請先選擇「${grpEl.dataset.groupName}」`);
        return;
      }
    }

    const sel = collectModalSelection();
    const sortedIds = [...sel.choiceIds].sort((a, b) => a - b);
    const signature = `${activeItem.id}|${sortedIds.join(',')}|${sel.note}`;

    const existing = cart.find((line) => line.signature === signature);
    if (existing) {
      existing.quantity = Math.min(20, existing.quantity + modalQty);
    } else {
      cart.push({
        signature,
        itemId: activeItem.id,
        name: activeItem.name,
        basePrice: activeItem.price_twd,
        unitTotal: activeItem.price_twd + sel.extra,
        quantity: modalQty,
        optionChoiceIds: sortedIds,
        optionsText: sel.labels.join(' / '),
        itemNote: sel.note,
      });
    }

    saveCart();
    closeModal(itemModal);
    showToast(`已加入「${activeItem.name}」`);
  });

  // ===== Cart Drawer =====
  document.getElementById('openCartBtn').addEventListener('click', () => {
    renderCartModal();
    openModal(cartModal);
  });

  function renderCartModal() {
    if (cart.length === 0) {
      cartItemsList.innerHTML = '<div class="empty-state">購物車是空的，快去挑選餐點吧！</div>';
      cartSummaryTotal.textContent = formatTwd(0);
      submitOrderBtn.disabled = true;
      return;
    }

    submitOrderBtn.disabled = false;
    cartItemsList.innerHTML = cart.map((line, idx) => `
      <div class="cart-row">
        <div class="cart-row__top">
          <div>
            <strong>${escapeHtml(line.name)}</strong>
            ${line.optionsText ? `<p class="cart-row__opt">${escapeHtml(line.optionsText)}</p>` : ''}
            ${line.itemNote ? `<p class="cart-row__opt">備註：${escapeHtml(line.itemNote)}</p>` : ''}
          </div>
          <span class="cart-row__price">${formatTwd(line.unitTotal * line.quantity)}</span>
        </div>
        <div class="cart-row__bot">
          <button type="button" class="btn btn--outline btn--sm js-remove-line" data-idx="${idx}">移除</button>
          <div class="qty-stepper">
            <button type="button" class="js-dec-line" data-idx="${idx}" aria-label="減少">−</button>
            <span>${line.quantity}</span>
            <button type="button" class="js-inc-line" data-idx="${idx}" aria-label="增加">+</button>
          </div>
        </div>
      </div>
    `).join('');

    const { total } = calcCartTotals();
    cartSummaryTotal.textContent = formatTwd(total);

    cartItemsList.querySelectorAll('.js-remove-line').forEach((btn) => {
      btn.addEventListener('click', () => {
        cart.splice(Number(btn.dataset.idx), 1);
        saveCart();
        renderCartModal();
      });
    });
    cartItemsList.querySelectorAll('.js-dec-line').forEach((btn) => {
      btn.addEventListener('click', () => {
        const i = Number(btn.dataset.idx);
        if (cart[i].quantity > 1) cart[i].quantity -= 1;
        else cart.splice(i, 1);
        saveCart();
        renderCartModal();
      });
    });
    cartItemsList.querySelectorAll('.js-inc-line').forEach((btn) => {
      btn.addEventListener('click', () => {
        const i = Number(btn.dataset.idx);
        if (cart[i].quantity < 20) cart[i].quantity += 1;
        saveCart();
        renderCartModal();
      });
    });
  }

  // ===== Submit Order =====
  submitOrderBtn.addEventListener('click', async () => {
    if (submitting) return;
    if (!tableCode) {
      closeModal(cartModal);
      openModal(tableModal);
      return;
    }
    if (cart.length === 0) {
      showToast('購物車是空的');
      return;
    }

    submitting = true;
    submitOrderBtn.disabled = true;
    submitOrderBtn.textContent = '訂單送出中…';

    try {
      const res = await fetch('/api/orders', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          table_code: tableCode,
          idempotency_key: idempotencyKey,
          note: (orderNoteInput.value || '').trim(),
          items: cart.map((line) => ({
            item_id: line.itemId,
            quantity: line.quantity,
            option_choice_ids: line.optionChoiceIds,
            item_note: line.itemNote,
          })),
        }),
      });

      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || '送單失敗，請稍後再試');
        return;
      }

      // 成功送出：清空本機購物車並跳轉獨立單號憑單頁
      cart = [];
      try { localStorage.removeItem(CART_KEY); } catch {}
      renderCartBar();
      window.location.href = data.redirect_url;
    } catch {
      showToast('網路連線異常，請重試（不會重複出單）');
    } finally {
      submitting = false;
      submitOrderBtn.disabled = false;
      submitOrderBtn.textContent = '確認送出訂單';
    }
  });

  renderCartBar();
})();
