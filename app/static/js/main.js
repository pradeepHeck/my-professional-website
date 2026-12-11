document.addEventListener("DOMContentLoaded", () => {
  // 1. Form submit loading indicator
  document.querySelectorAll("form[data-loading-submit]").forEach((form) => {
    form.addEventListener("submit", () => {
      const btn = form.querySelector("button[type='submit'], input[type='submit']");
      if (btn && !btn.disabled) {
        btn.dataset.originalText = btn.innerHTML;
        btn.disabled = true;
        btn.innerHTML =
          '<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>Processing...';
        setTimeout(() => {
          btn.disabled = false;
          if (btn.dataset.originalText) {
            btn.innerHTML = btn.dataset.originalText;
          }
        }, 8000);
      }
    });
  });

  // 2. Scrap Price Calculator (Public Calculator Page)
  const calcContainer = document.getElementById("scrap-calculator-app");
  if (calcContainer) {
    const categorySelect = document.getElementById("calc-category");
    const weightInput = document.getElementById("calc-weight");
    const rateEl = document.getElementById("calc-rate");
    const weightSummaryEl = document.getElementById("calc-weight-summary");
    const totalEl = document.getElementById("calc-total");
    const bookLink = document.getElementById("calc-book-link");
    const addLineBtn = document.getElementById("calc-add-item");
    const multiBody = document.getElementById("calc-multi-body");
    const multiTotalEl = document.getElementById("calc-multi-total");
    const multiWeightEl = document.getElementById("calc-multi-weight");

    const multiItems = [];

    const updateSingleEstimate = () => {
      const selectedOption = categorySelect.options[categorySelect.selectedIndex];
      const rate = parseFloat(selectedOption?.dataset?.price || "0") || 0;
      const weight = Math.max(0, parseFloat(weightInput.value || "0") || 0);
      const total = rate * weight;

      if (rateEl) rateEl.textContent = `₹${rate.toFixed(2)} / kg`;
      if (weightSummaryEl) weightSummaryEl.textContent = `${weight.toFixed(2)} kg`;
      if (totalEl) totalEl.textContent = `₹${total.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

      if (bookLink && selectedOption?.value) {
        const baseHref = bookLink.dataset.baseUrl || "/schedule-pickup";
        bookLink.href = `${baseHref}?category_id=${encodeURIComponent(selectedOption.value)}&weight=${encodeURIComponent(weight > 0 ? weight : 5)}`;
      }
    };

    const renderMultiItems = () => {
      if (!multiBody) return;
      if (multiItems.length === 0) {
        multiBody.innerHTML =
          '<tr><td colspan="5" class="text-center text-muted py-3">Add items above to calculate a combined scrap basket estimate.</td></tr>';
        if (multiTotalEl) multiTotalEl.textContent = "₹0.00";
        if (multiWeightEl) multiWeightEl.textContent = "0.00 kg";
        return;
      }

      let grandTotal = 0;
      let grandWeight = 0;
      multiBody.innerHTML = multiItems
        .map((item, idx) => {
          grandTotal += item.subtotal;
          grandWeight += item.weight;
          return `
            <tr>
              <td class="fw-medium">${item.name}</td>
              <td>₹${item.rate.toFixed(2)}/kg</td>
              <td>${item.weight.toFixed(2)} kg</td>
              <td class="fw-semibold text-primary">₹${item.subtotal.toFixed(2)}</td>
              <td class="text-end">
                <button type="button" class="btn btn-sm btn-outline-danger" data-remove-idx="${idx}" aria-label="Remove item">
                  <i class="bi bi-trash"></i>
                </button>
              </td>
            </tr>`;
        })
        .join("");

      if (multiTotalEl) {
        multiTotalEl.textContent = `₹${grandTotal.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
      }
      if (multiWeightEl) {
        multiWeightEl.textContent = `${grandWeight.toFixed(2)} kg`;
      }

      multiBody.querySelectorAll("[data-remove-idx]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const idx = parseInt(btn.dataset.removeIdx, 10);
          multiItems.splice(idx, 1);
          renderMultiItems();
        });
      });
    };

    categorySelect?.addEventListener("change", updateSingleEstimate);
    weightInput?.addEventListener("input", updateSingleEstimate);

    addLineBtn?.addEventListener("click", () => {
      const selectedOption = categorySelect.options[categorySelect.selectedIndex];
      const name = selectedOption?.dataset?.name || selectedOption?.textContent || "Scrap";
      const rate = parseFloat(selectedOption?.dataset?.price || "0") || 0;
      const weight = parseFloat(weightInput.value || "0") || 0;
      if (weight <= 0) {
        weightInput.focus();
        return;
      }
      multiItems.push({
        id: selectedOption.value,
        name,
        rate,
        weight,
        subtotal: rate * weight,
      });
      renderMultiItems();
    });

    updateSingleEstimate();
    renderMultiItems();
  }

  // 3. Booking Form Live Price Preview & Area->Pincode Autofill
  const bookingCategory = document.getElementById("booking-category-select");
  const bookingWeight = document.getElementById("booking-weight-input");
  const bookingRatePreview = document.getElementById("booking-rate-preview");
  const bookingEstimatePreview = document.getElementById("booking-estimate-preview");

  if (bookingCategory && bookingWeight && window.SCRAPKART_RATES) {
    const updateBookingEstimate = () => {
      const catId = bookingCategory.value;
      const rate = parseFloat(window.SCRAPKART_RATES[catId] || "0") || 0;
      const weight = Math.max(0, parseFloat(bookingWeight.value || "0") || 0);
      const est = rate * weight;
      if (bookingRatePreview) bookingRatePreview.textContent = `₹${rate.toFixed(2)}/kg`;
      if (bookingEstimatePreview) {
        bookingEstimatePreview.textContent = `₹${est.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
      }
    };
    bookingCategory.addEventListener("change", updateBookingEstimate);
    bookingWeight.addEventListener("input", updateBookingEstimate);
    updateBookingEstimate();
  }

  // Mumbai area preset helper on booking/register forms
  const areaQuickSelect = document.getElementById("mumbai-area-quick");
  const areaTextInput = document.getElementById("area-input");
  const pincodeInput = document.getElementById("pincode-input");
  if (areaQuickSelect) {
    areaQuickSelect.addEventListener("change", () => {
      const opt = areaQuickSelect.options[areaQuickSelect.selectedIndex];
      if (!opt || !opt.value) return;
      if (areaTextInput) areaTextInput.value = opt.value;
      if (pincodeInput && opt.dataset.pincode) pincodeInput.value = opt.dataset.pincode;
    });
  }

  // 4. Multi-Image Upload Preview + Client Validation
  const imageInput = document.getElementById("scrap-images-input");
  const previewContainer = document.getElementById("scrap-images-preview");
  const imageErrorBox = document.getElementById("scrap-images-error");
  if (imageInput && previewContainer) {
    imageInput.addEventListener("change", () => {
      previewContainer.innerHTML = "";
      if (imageErrorBox) {
        imageErrorBox.classList.add("d-none");
        imageErrorBox.textContent = "";
      }

      const files = Array.from(imageInput.files || []);
      if (files.length > 5) {
        if (imageErrorBox) {
          imageErrorBox.textContent = "Maximum 5 images allowed per pickup request.";
          imageErrorBox.classList.remove("d-none");
        }
        imageInput.value = "";
        return;
      }

      const allowedTypes = ["image/jpeg", "image/png", "image/webp"];
      for (const file of files) {
        if (!allowedTypes.includes(file.type)) {
          if (imageErrorBox) {
            imageErrorBox.textContent = `'${file.name}' is not a supported JPG, PNG, or WEBP image.`;
            imageErrorBox.classList.remove("d-none");
          }
          imageInput.value = "";
          previewContainer.innerHTML = "";
          return;
        }
        if (file.size > 5 * 1024 * 1024) {
          if (imageErrorBox) {
            imageErrorBox.textContent = `'${file.name}' exceeds the 5 MB limit.`;
            imageErrorBox.classList.remove("d-none");
          }
          imageInput.value = "";
          previewContainer.innerHTML = "";
          return;
        }
        const reader = new FileReader();
        reader.onload = (ev) => {
          const item = document.createElement("div");
          item.className = "sk-upload-preview-item";
          item.innerHTML = `<img src="${ev.target.result}" alt="${file.name}">`;
          previewContainer.appendChild(item);
        };
        reader.readAsDataURL(file);
      }
    });
  }

  // 5. Admin Request Detail auto-calculate final price from verified weight
  const verifiedWeightInput = document.getElementById("admin-verified-weight");
  const finalPriceInput = document.getElementById("admin-final-price");
  const rateSnapshotEl = document.getElementById("admin-rate-snapshot");
  const autoCalcBtn = document.getElementById("admin-autocalc-price");
  if (verifiedWeightInput && finalPriceInput && rateSnapshotEl) {
    const rateVal = parseFloat(rateSnapshotEl.dataset.rate || "0") || 0;
    const recalc = () => {
      const wt = parseFloat(verifiedWeightInput.value || "0");
      if (wt > 0 && rateVal >= 0) {
        finalPriceInput.value = (wt * rateVal).toFixed(2);
      }
    };
    autoCalcBtn?.addEventListener("click", recalc);
  }
});
