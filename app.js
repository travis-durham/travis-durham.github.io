(() => {
  const gridEl = document.getElementById("photo-grid");
  const contactEl = document.getElementById("contact-info");

  const lightboxEl = document.getElementById("lightbox");
  const lightboxImg = document.getElementById("lightbox-img");
  const lightboxCounter = document.getElementById("lightbox-counter");
  const lightboxBuilding = document.getElementById("lightbox-building");
  const lightboxCredit = document.getElementById("lightbox-credit");
  const lightboxYear = document.getElementById("lightbox-year");
  const lightboxDescription = document.getElementById("lightbox-description");
  const btnClose = document.getElementById("lightbox-close");
  const btnPrev = document.getElementById("lightbox-prev");
  const btnNext = document.getElementById("lightbox-next");

  let photos = [];
  let projectPhotosMap = new Map();
  let activeCarousel = [];
  let currentIndex = -1;
  let lastFocusedEl = null;
  let touchStartX = 0;

  function renderContact(site) {
    if (!site || !site.contact || !contactEl) return;
    const c = site.contact;
    const lines = [];

    if (c.addressLine1) {
      lines.push(`<span class="contact-line">${escapeHtml(c.addressLine1)}</span>`);
    }
    if (c.addressLine2) {
      lines.push(`<span class="contact-line">${escapeHtml(c.addressLine2)}</span>`);
    }
    if (c.phone) {
      const digits = c.phone.replace(/[^0-9+]/g, "");
      lines.push(
        `<span class="contact-line">p <a href="tel:${escapeHtml(digits)}">${escapeHtml(c.phone)}</a></span>`
      );
    }
    if (c.mobile) {
      const digits = c.mobile.replace(/[^0-9+]/g, "");
      lines.push(
        `<span class="contact-line">m <a href="tel:${escapeHtml(digits)}">${escapeHtml(c.mobile)}</a></span>`
      );
    }
    if (c.fax) {
      lines.push(`<span class="contact-line">f ${escapeHtml(c.fax)}</span>`);
    }
    if (c.email) {
      lines.push(
        `<span class="contact-line"><a href="mailto:${escapeHtml(c.email)}">${escapeHtml(c.email)}</a></span>`
      );
    }

    if (lines.length > 0) {
      contactEl.innerHTML = lines.join("");
    }
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderGrid(items) {
    const frag = document.createDocumentFragment();

    items.forEach((item, index) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "photo-tile";
      btn.setAttribute("role", "listitem");
      btn.setAttribute(
        "aria-label",
        [item.building, item.credit, item.year].filter(Boolean).join(", ")
      );

      const img = document.createElement("img");
      img.src = item.thumb;
      img.alt = item.building;
      img.loading = index < 8 ? "eager" : "lazy";
      img.decoding = "async";

      const overlay = document.createElement("span");
      overlay.className = "tile-overlay";
      overlay.setAttribute("aria-hidden", "true");

      const bEl = document.createElement("span");
      bEl.className = "tile-building";
      bEl.textContent = item.building;
      overlay.appendChild(bEl);

      if (item.credit) {
        const cEl = document.createElement("span");
        cEl.className = "tile-credit";
        cEl.textContent = item.credit;
        overlay.appendChild(cEl);
      }

      if (item.year) {
        const yEl = document.createElement("span");
        yEl.className = "tile-year";
        yEl.textContent = item.year;
        overlay.appendChild(yEl);
      }

      btn.appendChild(img);
      btn.appendChild(overlay);
      btn.addEventListener("click", () => openLightbox(item, btn));

      frag.appendChild(btn);
    });

    gridEl.innerHTML = "";
    gridEl.appendChild(frag);
  }

  function formatCounter(index, total) {
    const pad = (n) => String(n).padStart(2, "0");
    return `${pad(index + 1)} / ${pad(total)}`;
  }

  function updateLightbox(index) {
    const item = activeCarousel[index];
    if (!item) return;

    currentIndex = index;
    const total = activeCarousel.length;
    const hasMultiple = total > 1;

    lightboxImg.src = item.full;
    lightboxImg.alt = item.building;
    lightboxCounter.textContent = hasMultiple ? formatCounter(index, total) : "";
    btnPrev.hidden = !hasMultiple;
    btnNext.hidden = !hasMultiple;
    lightboxBuilding.textContent = item.building || "";
    lightboxCredit.textContent = item.credit || "";
    lightboxYear.textContent = item.year || "";
    lightboxDescription.textContent = item.description || "";

    // Preload adjacent project photos for instant stepping
    if (hasMultiple) {
      const nextItem = activeCarousel[(index + 1) % total];
      const prevItem = activeCarousel[(index - 1 + total) % total];
      if (nextItem) new Image().src = nextItem.full;
      if (prevItem) new Image().src = prevItem.full;
    }
  }

  function openLightbox(item, triggerEl) {
    lastFocusedEl = triggerEl || document.activeElement;
    const key = item.project || item.id;
    activeCarousel = projectPhotosMap.get(key) || [item];
    const startIndex = Math.max(
      0,
      activeCarousel.findIndex((p) => p.id === item.id)
    );
    updateLightbox(startIndex);
    lightboxEl.classList.add("is-open");
    lightboxEl.setAttribute("aria-hidden", "false");
    document.body.classList.add("lightbox-open");
    btnClose.focus();
  }

  function closeLightbox() {
    lightboxEl.classList.remove("is-open");
    lightboxEl.setAttribute("aria-hidden", "true");
    document.body.classList.remove("lightbox-open");
    if (lastFocusedEl && typeof lastFocusedEl.focus === "function") {
      lastFocusedEl.focus();
    }
  }

  function step(delta) {
    if (activeCarousel.length <= 1) return;
    const next = (currentIndex + delta + activeCarousel.length) % activeCarousel.length;
    updateLightbox(next);
  }

  btnClose.addEventListener("click", closeLightbox);
  btnPrev.addEventListener("click", () => step(-1));
  btnNext.addEventListener("click", () => step(1));

  lightboxEl.addEventListener("click", (e) => {
    if (e.target === lightboxEl || e.target.classList.contains("lightbox-stage") || e.target.classList.contains("lightbox-img-wrap")) {
      closeLightbox();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (!lightboxEl.classList.contains("is-open")) return;
    if (e.key === "Escape") closeLightbox();
    else if (e.key === "ArrowRight") step(1);
    else if (e.key === "ArrowLeft") step(-1);
  });

  lightboxEl.addEventListener(
    "touchstart",
    (e) => {
      if (e.touches.length === 1) touchStartX = e.touches[0].clientX;
    },
    { passive: true }
  );

  lightboxEl.addEventListener(
    "touchend",
    (e) => {
      if (!touchStartX || e.changedTouches.length !== 1) return;
      const dx = e.changedTouches[0].clientX - touchStartX;
      touchStartX = 0;
      if (Math.abs(dx) > 48) {
        step(dx < 0 ? 1 : -1);
      }
    },
    { passive: true }
  );

  const SESSION_ORDER_KEY = "tda_grid_order_v1";

  function shuffleArray(arr) {
    const copy = arr.slice();
    for (let i = copy.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [copy[i], copy[j]] = [copy[j], copy[i]];
    }
    return copy;
  }

  /**
   * Randomize photo order once per visitor session while avoiding clustering
   * multiple views of the same project right next to each other.
   */
  function getSessionOrderedPhotos(items) {
    const byId = new Map(items.map((item) => [item.id, item]));

    try {
      const saved = sessionStorage.getItem(SESSION_ORDER_KEY);
      if (saved) {
        const ids = JSON.parse(saved);
        if (Array.isArray(ids)) {
          const ordered = [];
          const seen = new Set();
          ids.forEach((id) => {
            if (byId.has(id) && !seen.has(id)) {
              ordered.push(byId.get(id));
              seen.add(id);
            }
          });
          // Append any newly added photos not yet in the saved order
          items.forEach((item) => {
            if (!seen.has(item.id)) ordered.push(item);
          });
          if (ordered.length === items.length) {
            return ordered;
          }
        }
      }
    } catch (_) {
      // Ignore storage errors (e.g. private browsing restrictions)
    }

    // Group by project, shuffle photos inside each project and shuffle project order,
    // then interleave round-robin with fresh project order per pass for natural variety.
    const groups = new Map();
    items.forEach((item) => {
      const key = item.project || item.id;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(item);
    });

    const buckets = Array.from(groups.values()).map((g) => shuffleArray(g));
    const ordered = [];
    while (buckets.some((b) => b.length > 0)) {
      const active = shuffleArray(buckets.filter((b) => b.length > 0));
      active.forEach((bucket) => {
        const candidate = bucket.pop();
        // Avoid placing the same project immediately adjacent across round boundaries
        if (
          ordered.length > 0 &&
          ordered[ordered.length - 1].project === candidate.project &&
          active.length > 1
        ) {
          bucket.unshift(candidate);
        } else {
          ordered.push(candidate);
        }
      });
      // Drain any single-project remainder safely
      const remaining = buckets.filter((b) => b.length > 0);
      if (remaining.length === 1 && remaining[0].length > 0) {
        while (remaining[0].length > 0) {
          ordered.push(remaining[0].pop());
        }
      }
    }

    try {
      sessionStorage.setItem(
        SESSION_ORDER_KEY,
        JSON.stringify(ordered.map((item) => item.id))
      );
    } catch (_) {
      // Ignore storage errors
    }

    return ordered;
  }

  async function init() {
    try {
      const [photosRes, siteRes] = await Promise.all([
        fetch("data/photos.json"),
        fetch("site.json").catch(() => null),
      ]);

      if (siteRes && siteRes.ok) {
        renderContact(await siteRes.json());
      }

      if (photosRes.ok) {
        const rawPhotos = await photosRes.json();
        projectPhotosMap = new Map();
        rawPhotos.forEach((item) => {
          const key = item.project || item.id;
          if (!projectPhotosMap.has(key)) projectPhotosMap.set(key, []);
          projectPhotosMap.get(key).push(item);
        });
        photos = getSessionOrderedPhotos(rawPhotos);
        renderGrid(photos);
      }
    } catch (err) {
      console.error("Failed to load portfolio data:", err);
    }
  }

  init();
})();
