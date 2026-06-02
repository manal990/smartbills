let ownerInvoices = [];
let currentMonth = "";
let currentOwnerId = null;

const months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const paymentColors = { Cash: "#76937C", Mada: "#4F8F67", Installments: "#E5B85C", "Apple Pay": "#1A2634" };
const chartColors = ["#76937C", "#5F7F67", "#A8BDA7", "#E5B85C", "#D98B6A", "#6C8A78"];

const USE_DEMO_INVOICES = false;
const demoOwnerInvoices = [];

// Analytics API base URL
const ANALYTICS_API = "http://localhost:8000";

async function getOwnerIdFromSession() {
  try {
    const res = await fetch("php/get_owner_session.php");
    if (res.ok) {
      const data = await res.json();
      return data.owner_id || null;
    }
  } catch (e) {
    console.warn("Could not fetch owner session:", e);
  }
  return null;
}

async function loadOwnerInvoices() {
  // Get owner_id from session first
  currentOwnerId = await getOwnerIdFromSession();
  console.log("Analytics loading for owner_id:", currentOwnerId);

  try {
    const ownerParam = currentOwnerId ? `owner_id=${currentOwnerId}` : "";
    const apiRes = await fetch(`${ANALYTICS_API}/api/invoices?${ownerParam}`);
    if (apiRes.ok) {
      const data = await apiRes.json();
      ownerInvoices = Array.isArray(data) && data.length ? data : (USE_DEMO_INVOICES ? demoOwnerInvoices : []);
    } else {
      throw new Error(`analytics_api: HTTP ${apiRes.status}`);
    }
  } catch (apiErr) {
    console.warn("analytics_api.py not available, trying PHP...", apiErr);
    try {
      const response = await fetch("php/owner_api.php?action=list");
      if (!response.ok) throw new Error("Could not load owner invoices");
      const data = await response.json();
      ownerInvoices = Array.isArray(data) && data.length ? data : (USE_DEMO_INVOICES ? demoOwnerInvoices : []);
    } catch (error) {
      console.warn("Database not available.", error);
      ownerInvoices = USE_DEMO_INVOICES ? demoOwnerInvoices : [];
    }
  }

  const currentDate = new Date();
  const defaultMonth = months[currentDate.getMonth()];
  currentMonth = defaultMonth;
  
  document.getElementById("selectedMonth").textContent = currentMonth;
  document.querySelectorAll(".month-grid div").forEach((item) => {
    const itemMonth = months.find((m) => m.slice(0, 3).toLowerCase() === item.textContent.trim().toLowerCase());
    item.classList.toggle("active-month", itemMonth === currentMonth);
  });

  renderOwnerAnalysis();
  runOwnerAnalysisTests();
}

window.toggleMonths = function toggleMonths() {
  const wrapper = document.querySelector(".month-wrapper");
  const list = document.getElementById("monthList");
  const isOpen = list.style.display === "block";

  list.style.display = isOpen ? "none" : "block";
  wrapper.classList.toggle("active", !isOpen);
};

window.selectMonth = function selectMonth(month) {
  currentMonth = month;

  document.getElementById("selectedMonth").textContent = month;
  document.getElementById("monthList").style.display = "none";
  document.querySelector(".month-wrapper").classList.remove("active");

  document.querySelectorAll(".month-grid div").forEach((item) => {
    const itemMonth = months.find((m) => m.slice(0, 3).toLowerCase() === item.textContent.trim().toLowerCase());
    item.classList.toggle("active-month", itemMonth === month);
  });

  renderOwnerAnalysis();
  loadChart();
};

document.addEventListener("click", function (event) {
  const wrapper = document.querySelector(".month-wrapper");
  if (wrapper && !wrapper.contains(event.target)) {
    document.getElementById("monthList").style.display = "none";
    wrapper.classList.remove("active");
  }
});

window.toggleTooltip = function toggleTooltip(id) {
  const tooltip = document.getElementById(id);
  if (!tooltip) return;

  document.querySelectorAll(".tooltip").forEach((tip) => {
    if (tip.id !== id) tip.style.display = "none";
  });

  tooltip.style.display = tooltip.style.display === "block" ? "none" : "block";
};

function renderOwnerAnalysis() {
  if (!currentMonth) {
    renderEmptyState();
    return;
  }

  const monthInvoices = ownerInvoices.filter((invoice) => getInvoiceMonth(invoice) === currentMonth);
  const totalRevenue = monthInvoices.reduce((sum, invoice) => sum + getInvoiceAmount(invoice), 0);
  const totalInvoices = monthInvoices.length;
  const avgOrderValue = totalInvoices > 0 ? totalRevenue / totalInvoices : 0;

  // Check if there is data for this month
  const hasData = totalInvoices > 0;

  if (hasData) {
    // Show actual data
    document.getElementById("totalRevenue").textContent = formatNumber(totalRevenue);
    document.getElementById("totalInvoices").textContent = totalInvoices;
    document.getElementById("avgOrderValue").textContent = formatNumber(avgOrderValue);
    
    // Render all cards with data
    updateRevenueTarget();
    renderPaymentDistribution(monthInvoices);
    renderTopSellingItems(monthInvoices);
    renderRevenueTrend();
    renderBreakdown(monthInvoices);
  } else {
    // Show "No Data" message for empty months
    document.getElementById("totalRevenue").textContent = "—";
    document.getElementById("totalInvoices").textContent = "—";
    document.getElementById("avgOrderValue").textContent = "—";
    
    // Reset target bar
    const fill = document.getElementById("targetFill");
    const text = document.getElementById("targetText");
    if (fill) fill.style.width = "0%";
    if (text) text.innerHTML = "No revenue data for this month";
    
    // Show empty messages for all cards
    document.getElementById("topSellingItems").innerHTML = '<div class="empty-note">No sales data for this month</div>';
    document.getElementById("breakdownList").innerHTML = '<div class="empty-note">No product data for this month</div>';
    document.getElementById("paymentLegend").innerHTML = '<div class="empty-note">No payment data for this month</div>';
    document.getElementById("revenueTrendSvg").innerHTML = '';
    
    // Clear canvases
    clearCanvas("paymentPie");
    clearCanvas("breakdownDonut");
  }
  
  // Always load chart (electricity data may still exist)
  loadChart();
}

function renderEmptyState() {
  document.getElementById("totalRevenue").textContent = "—";
  document.getElementById("totalInvoices").textContent = "—";
  document.getElementById("avgOrderValue").textContent = "—";
  document.getElementById("targetFill").style.width = "0%";
  document.getElementById("targetText").innerHTML = "Remaining to target: 0 SAR";
  document.getElementById("topSellingItems").innerHTML = '<div class="empty-note">No data yet</div>';
  document.getElementById("breakdownList").innerHTML = "";
  document.getElementById("revenueTrendSvg").innerHTML = "";
  document.getElementById("paymentLegend").innerHTML = "";
  clearCanvas("paymentPie");
  clearCanvas("breakdownDonut");
  showEmptyHistogram("No data available");
}

function getInvoiceAmount(invoice) {
  return Number(invoice.total || invoice.total_amount || invoice.amount || invoice.price || invoice.revenue || 0);
}

function getInvoiceMonth(invoice) {
  if (invoice.month) return normalizeMonth(invoice.month);
  const dateValue = invoice.date || invoice.invoice_date || invoice.created_at || invoice.createdAt;
  if (!dateValue) return "";
  const date = new Date(dateValue);
  if (isNaN(date.getTime())) return "";
  return months[date.getMonth()];
}

function normalizeMonth(monthValue) {
  const value = String(monthValue || "").trim();
  const fullIndex = months.findIndex((month) => month.toLowerCase() === value.toLowerCase());
  if (fullIndex >= 0) return months[fullIndex];
  const shortIndex = months.findIndex((month) => month.slice(0, 3).toLowerCase() === value.toLowerCase());
  if (shortIndex >= 0) return months[shortIndex];
  return value;
}

function getPaymentMethod(invoice) {
  const method = String(invoice.payment_method || invoice.payment || invoice.method || "Cash").toLowerCase();
  if (method.includes("apple")) return "Apple Pay";
  if (method.includes("mada") || method.includes("card") || method.includes("network")) return "Mada";
  if (method.includes("install")) return "Installments";
  return "Cash";
}

function getItemName(invoice) {
  return invoice.product_name || invoice.item_name || invoice.name || invoice.category || "Unknown";
}

function getQuantity(invoice) {
  return Number(invoice.quantity || invoice.qty || 1);
}

function getMonthlyRevenueTotals() {
  return months.map((month) => ownerInvoices.filter((invoice) => getInvoiceMonth(invoice) === month).reduce((sum, invoice) => sum + getInvoiceAmount(invoice), 0));
}

window.updateRevenueTarget = function updateRevenueTarget() {
  const displayedRevenueTotal = getDisplayedInvoicesRevenueForTarget();
  const targetInput = document.getElementById("revenueTarget");

  // Restore saved value if input is empty (page reload)
  if (!targetInput.value) {
    const saved = localStorage.getItem("revenueTargetValue");
    if (saved) targetInput.value = saved;
  }

  const target = Number(targetInput.value);
  const fill = document.getElementById("targetFill");
  const text = document.getElementById("targetText");

  // Save on every call
  if (targetInput.value) localStorage.setItem("revenueTargetValue", targetInput.value);

  if (!target || target <= 0) {
    fill.style.width = "0%";
    fill.style.background = createTargetGradient(0);
    text.innerHTML = "Remaining to target: 0 SAR";
    return;
  }

  const percent = Math.min((displayedRevenueTotal / target) * 100, 100);
  const remaining = Math.max(target - displayedRevenueTotal, 0);

  fill.style.width = percent + "%";
  fill.style.background = createTargetGradient(percent);

  if (remaining <= 0) {
    text.innerHTML = '<span class="target-status">Target achieved</span>';
    return;
  }

  text.innerHTML = `Remaining to target: ${formatNumber(remaining)} SAR`;
};

function getDisplayedInvoicesRevenueForTarget() {
  if (!currentMonth) return 0;
  return ownerInvoices
    .filter((invoice) => getInvoiceMonth(invoice) === currentMonth)
    .reduce((sum, invoice) => sum + getInvoiceAmount(invoice), 0);
}

function createTargetGradient(percent) {
  if (percent < 40) return "linear-gradient(90deg, #ef4444, #ff9f00)";
  if (percent < 75) return "linear-gradient(90deg, #ef4444, #ff9f00, #d4e600)";
  return "linear-gradient(90deg, #ef4444, #ff9f00, #d4e600, #25c064)";
}

function renderPaymentDistribution(data) {
  clearCanvas("paymentPie");
  if (!data.length) {
    document.getElementById("paymentLegend").innerHTML = '<div class="empty-note">No payment data for this month</div>';
    return;
  }
  
  const totals = { Cash: 0, Mada: 0, Installments: 0, "Apple Pay": 0 };
  data.forEach((invoice) => {
    const method = getPaymentMethod(invoice);
    totals[method] += getInvoiceAmount(invoice);
  });
  const labels = Object.keys(totals);
  const values = Object.values(totals);
  const colors = labels.map((label) => paymentColors[label]);
  const totalPaymentAmount = values.reduce((sum, value) => sum + value, 0);

  if (totalPaymentAmount === 0) {
    document.getElementById("paymentLegend").innerHTML = '<div class="empty-note">No payment data for this month</div>';
    return;
  }

  drawModernDonutChart("paymentPie", values, colors);

  document.getElementById("paymentLegend").innerHTML = labels.map((label, index) => `
    <div class="pay-legend-item">
      <div class="pay-dot" style="background:${colors[index]}"></div>
      <span>${label} ${Math.round((values[index] / totalPaymentAmount) * 100)}%</span>
    </div>
  `).join("");
}

function renderTopSellingItems(data) {
  if (!data.length) {
    document.getElementById("topSellingItems").innerHTML = '<div class="empty-note">No sales data for this month</div>';
    return;
  }
  const items = {};
  data.forEach((invoice) => {
    const name = getItemName(invoice);
    items[name] = (items[name] || 0) + getQuantity(invoice);
  });
  const sorted = Object.entries(items).sort((a, b) => b[1] - a[1]).slice(0, 3);
  
  if (sorted.length === 0) {
    document.getElementById("topSellingItems").innerHTML = '<div class="empty-note">No sales data for this month</div>';
    return;
  }
  
  document.getElementById("topSellingItems").innerHTML = sorted.map((item, index) => `
    <div class="item-row">
      <span>${index + 1}. ${item[0]}</span>
      <span>${item[1]} sales</span>
    </div>
  `).join("");
}

function renderRevenueTrend() {
  const monthlyTotals = getMonthlyRevenueTotals();
  const svg = document.getElementById("revenueTrendSvg");
  const labels = document.getElementById("revenueTrendLabels");
  const trendBars = document.querySelector(".trend-bars");
  if (!svg) return;

  const selectedIndex = months.indexOf(currentMonth);
  const activeIndex = selectedIndex >= 0 ? selectedIndex : 0;
  const visibleMonths = months.slice(0, activeIndex + 1);
  const visibleTotals = monthlyTotals.slice(0, activeIndex + 1);

  if (trendBars) {
    const bars = trendBars.querySelectorAll("span");
    trendBars.style.gridTemplateColumns = `repeat(${visibleMonths.length}, 1fr)`;
    bars.forEach((bar, index) => {
      bar.style.display = index < visibleMonths.length ? "block" : "none";
    });
  }

  if (labels) {
    labels.style.gridTemplateColumns = `repeat(${visibleMonths.length}, 1fr)`;
    labels.innerHTML = visibleMonths.map((month) => {
      const active = month === currentMonth ? " active" : "";
      return `<span class="${active}">${month.slice(0, 3)}</span>`;
    }).join("");
  }

  if (!visibleTotals.some((value) => value > 0)) {
    svg.innerHTML = '<text x="50" y="50" text-anchor="middle" fill="#888" font-size="10">No trend data available</text>';
    return;
  }

  const max = Math.max(...visibleTotals);
  const min = Math.min(...visibleTotals);
  const denominator = Math.max(visibleTotals.length - 1, 1);
  const pointsArray = visibleTotals.map((value, index) => {
    const x = visibleTotals.length === 1 ? 50 : 4 + (index / denominator) * 92;
    const y = max === min ? 50 : 82 - ((value - min) / (max - min)) * 64;
    return { x, y, value, month: visibleMonths[index] };
  });

  const points = pointsArray.map((point) => `${point.x},${point.y}`).join(" ");
  const activePoint = pointsArray[pointsArray.length - 1];
  const previousPoint = pointsArray[Math.max(0, pointsArray.length - 2)];
  const direction = activePoint.value >= previousPoint.value ? "up" : "down";
  const arrow = direction === "up" ? "▲" : "▼";
  const arrowY = direction === "up" ? Math.max(9, activePoint.y - 7) : Math.min(86, activePoint.y + 10);

  svg.innerHTML = `
    <defs>
      <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="rgba(118,147,124,.18)"/>
        <stop offset="100%" stop-color="rgba(118,147,124,0)"/>
      </linearGradient>
    </defs>
    <polyline points="${points}" fill="none" stroke="rgba(118,147,124,.20)" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" />
    <polyline points="${points}" fill="none" stroke="#5f7f67" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round" />
    ${pointsArray.map((point, index) => `<circle cx="${point.x}" cy="${point.y}" r="${index === pointsArray.length - 1 ? 2.8 : 1.5}" fill="${index === pointsArray.length - 1 ? '#1f5f3b' : '#76937C'}" opacity="${point.value ? 1 : .32}" />`).join("")}
    <text x="${activePoint.x}" y="${arrowY}" text-anchor="middle" font-size="8" font-weight="900" fill="#1f5f3b">${arrow}</text>
  `;
}

function renderBreakdown(data) {
  clearCanvas("breakdownDonut");
  if (!data.length) {
    document.getElementById("breakdownList").innerHTML = '<div class="empty-note">No product data for this month</div>';
    return;
  }
  const products = {};
  data.forEach((invoice) => {
    const productName = getItemName(invoice);
    const quantity = getQuantity(invoice);
    const amount = getInvoiceAmount(invoice);
    if (!products[productName]) products[productName] = { quantity: 0, amount: 0 };
    products[productName].quantity += quantity;
    products[productName].amount += amount;
  });
  const totalQuantity = Object.values(products).reduce((sum, item) => sum + item.quantity, 0);
  if (!totalQuantity) {
    document.getElementById("breakdownList").innerHTML = '<div class="empty-note">No product data for this month</div>';
    return;
  }
  const values = Object.entries(products).sort((a, b) => b[1].quantity - a[1].quantity).slice(0, 6).map(([name, item], index) => ({
    name,
    quantity: item.quantity,
    amount: item.amount,
    percent: Math.round((item.quantity / totalQuantity) * 100),
    color: chartColors[index % chartColors.length]
  }));
  drawDonutChart("breakdownDonut", values);
  document.getElementById("breakdownList").innerHTML = values.map((item) => `
    <div class="category-item">
      <div class="cat-left">
        <div class="cat-dot" style="background:${item.color}"></div>
        <div>
          <div class="cat-name" title="${item.name}">${item.name}</div>
          <div class="cat-sub">${item.quantity} orders • ${item.percent}% of demand</div>
        </div>
      </div>
      <div class="cat-amount">${formatNumber(item.amount)} SAR</div>
    </div>
  `).join("");
}

function getMonthNumber(monthName) {
  return months.indexOf(monthName) + 1;
}

function clearCanvas(id) {
  const canvas = document.getElementById(id);
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  canvas.width = canvas.clientWidth || 160;
  canvas.height = canvas.clientHeight || 120;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
}

function drawModernDonutChart(canvasId, values, colors) {
  const canvas = document.getElementById(canvasId);
  const ctx = canvas.getContext("2d");
  canvas.width = 220;
  canvas.height = 150;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const total = values.reduce((a, b) => a + b, 0);
  if (!total) {
    drawEmptyCircle(ctx, 110, 75, 58, 34);
    return;
  }
  let start = -0.5 * Math.PI;
  const gap = 0.04;
  values.forEach((value, index) => {
    if (value <= 0) return;
    const angle = (value / total) * Math.PI * 2 - gap;
    ctx.beginPath();
    ctx.arc(110, 75, 62, start + gap / 2, start + gap / 2 + angle);
    ctx.arc(110, 75, 36, start + gap / 2 + angle, start + gap / 2, true);
    ctx.closePath();
    ctx.fillStyle = colors[index % colors.length];
    ctx.shadowColor = colors[index % colors.length];
    ctx.shadowBlur = 8;
    ctx.fill();
    ctx.shadowBlur = 0;
    start += angle + gap;
  });
  ctx.beginPath();
  ctx.arc(110, 75, 34, 0, Math.PI * 2);
  ctx.fillStyle = "#ffffff";
  ctx.fill();
  const maxIndex = values.indexOf(Math.max(...values));
  const maxPercent = Math.round((values[maxIndex] / total) * 100);
  ctx.fillStyle = "#1a2634";
  ctx.font = "bold 14px Arial";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(maxPercent + "%", 110, 75);
}

function drawEmptyCircle(ctx, centerX, centerY, outerRadius, innerRadius) {
  ctx.beginPath();
  ctx.arc(centerX, centerY, outerRadius, 0, Math.PI * 2);
  ctx.arc(centerX, centerY, innerRadius, Math.PI * 2, 0, true);
  ctx.closePath();
  ctx.fillStyle = "rgba(118,147,124,.16)";
  ctx.fill();
}

function drawDonutChart(canvasId, values) {
  const canvas = document.getElementById(canvasId);
  const ctx = canvas.getContext("2d");
  canvas.width = 160;
  canvas.height = 150;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const total = values.reduce((sum, item) => sum + (item.quantity ?? item.amount), 0);
  if (!total) return;
  let start = -0.5 * Math.PI;
  values.forEach((item) => {
    const rawValue = item.quantity ?? item.amount;
    if (rawValue <= 0) return;
    const angle = (rawValue / total) * Math.PI * 2;
    ctx.beginPath();
    ctx.arc(75, 75, 68, start, start + angle);
    ctx.arc(75, 75, 34, start + angle, start, true);
    ctx.closePath();
    ctx.fillStyle = item.color;
    ctx.shadowColor = "rgba(26,38,52,.12)";
    ctx.shadowBlur = 5;
    ctx.fill();
    ctx.shadowBlur = 0;
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 2;
    ctx.stroke();
    const mid = start + angle / 2;
    ctx.fillStyle = "white";
    ctx.font = "bold 10px Arial";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(item.percent + "%", 75 + Math.cos(mid) * 51, 75 + Math.sin(mid) * 51);
    start += angle;
  });
  ctx.beginPath();
  ctx.arc(75, 75, 31, 0, Math.PI * 2);
  ctx.fillStyle = "#ffffff";
  ctx.fill();
  ctx.fillStyle = "#5f7f67";
  ctx.font = "bold 10px Arial";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText("Orders", 75, 69);
  ctx.font = "bold 9px Arial";
  ctx.fillText(formatNumber(total), 75, 82);
}

function formatNumber(value) {
  return Number(value || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });
}

function runOwnerAnalysisTests() {
  console.assert(typeof window.toggleMonths === "function", "toggleMonths should be globally available");
  console.assert(normalizeMonth("Feb") === "February", "normalizeMonth should convert short month names");
  console.assert(getInvoiceAmount({ total_amount: 150 }) === 150, "getInvoiceAmount should support total_amount");
  console.assert(getPaymentMethod({ payment_method: "Apple Pay" }) === "Apple Pay", "getPaymentMethod should support Apple Pay");
  console.assert(getMonthlyRevenueTotals().length === 12, "getMonthlyRevenueTotals should return 12 months");
  console.assert(formatNumber(1530) === "1,530", "formatNumber should add thousands separator");
}

loadOwnerInvoices();

/* ============================================================
   TOTAL PRICE DISTRIBUTION - smartbills_model.pkl
   ============================================================ */
let histChart = null;

// Function to update the status message below the chart
function updateModelStatusMessage(totalBills = 0, avgActual = null, avgPredicted = null, monthName = "") {
  const statusEl = document.getElementById("expectedRevenueStatus");
  if (!statusEl) return;
  
  if (totalBills > 0 && avgActual !== null && avgPredicted !== null) {
    // Model is active and showing real data
    statusEl.innerHTML = ` <strong>smartbills_model active</strong> | ${totalBills} electricity bills analyzed for ${monthName || currentMonth} | ` +
                         `Actual avg: ${Math.round(avgActual).toLocaleString()} SAR | ` +
                         `Predicted avg: ${Math.round(avgPredicted).toLocaleString()} SAR`;
    statusEl.style.color = "#5f7f67";
    statusEl.style.fontSize = "11px";
    statusEl.style.fontWeight = "500";
  } else if (totalBills === 0) {
    // No electricity data for this month
    statusEl.innerHTML = ` No electricity bills data for ${monthName || currentMonth} | Add data to electricity_bills table to enable smartbills_model predictions.`;
    statusEl.style.color = "#e5982e";
    statusEl.style.fontSize = "11px";
    statusEl.style.fontWeight = "500";
  } else {
    // Fallback - waiting for model
    statusEl.innerHTML = `🔄 Waiting for smartbills_model to analyze electricity consumption data...`;
    statusEl.style.color = "#888";
    statusEl.style.fontSize = "11px";
    statusEl.style.fontWeight = "500";
  }
}

function showEmptyHistogram(message = "No electricity data for this month") {
  const canvas = document.getElementById("histChart");
  const wrap = document.getElementById("revenueHistogramArea");
  const empty = document.getElementById("revenueHistogramEmpty");
  
  if (histChart) histChart.destroy();
  
  if (canvas) {
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width || 300, canvas.height || 150);
  }
  
  if (wrap) wrap.classList.add("is-empty");
  if (empty) {
    empty.style.display = "flex";
    const emptyStrong = empty.querySelector("strong");
    const emptyP = empty.querySelector("p");
    if (emptyStrong) emptyStrong.textContent = message;
    if (emptyP) emptyP.textContent = "Add electricity bills data to see predicted price distribution from smartbills_model.";
  }
  
  // Update status message for empty state
  updateModelStatusMessage(0, null, null, currentMonth);
}

function buildHistChart(bins, counts, avgActual = null, avgPredicted = null, totalBills = 0) {
  const canvas = document.getElementById("histChart");
  const wrap = document.getElementById("revenueHistogramArea");
  const empty = document.getElementById("revenueHistogramEmpty");
  
  if (!canvas) return;
  
  if (histChart) histChart.destroy();
  
  if (!bins || !bins.length || !counts || !counts.length) {
    showEmptyHistogram("No data from smartbills_model");
    return;
  }
  
  if (wrap) wrap.classList.remove("is-empty");
  if (empty) empty.style.display = "none";
  
  const ctx = canvas.getContext("2d");
  const total = counts.reduce((a, b) => a + b, 0) || 1;
  const mean = bins.reduce((a, b, i) => a + b * counts[i], 0) / total;
  const maxC = Math.max(...counts, 1);
  const curve = bins.map(b => Math.exp(-0.5 * ((b - mean) / 200) ** 2) * maxC * 1.05);
  
  // Update mini stats if elements exist
  const avgActualEl = document.getElementById("avgActualPrice");
  const avgPredictedEl = document.getElementById("avgPredictedPrice");
  const totalBillsEl = document.getElementById("totalBillsCount");
  
  if (avgActualEl) avgActualEl.textContent = avgActual !== null ? `${Math.round(avgActual).toLocaleString()} SAR` : "—";
  if (avgPredictedEl) avgPredictedEl.textContent = avgPredicted !== null ? `${Math.round(avgPredicted).toLocaleString()} SAR` : "—";
  if (totalBillsEl) totalBillsEl.textContent = totalBills || "0";
  
  // Update the status message below the chart
  updateModelStatusMessage(totalBills, avgActual, avgPredicted, currentMonth);
  
  histChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels: bins.map(v => Math.round(v).toLocaleString()),
      datasets: [
        {
          type: "bar",
          data: counts,
          backgroundColor: "rgba(118,147,124,0.72)",
          borderColor: "rgba(118,147,124,0.9)",
          borderWidth: 1,
          borderRadius: 3,
          barPercentage: 0.95,
          categoryPercentage: 1,
          label: "Number of Invoices"
        },
        {
          type: "line",
          data: curve,
          borderColor: "rgba(44,62,80,0.6)",
          borderWidth: 2,
          pointRadius: 0,
          fill: false,
          tension: 0.4,
          label: "Distribution Curve"
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: true,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (context) => {
              if (context.dataset.label === "Number of Invoices") {
                return `${context.raw} invoices`;
              }
              return null;
            }
          }
        }
      },
      scales: {
        x: {
          title: { display: true, text: "Predicted Price (SAR)", font: { size: 10 }, color: "#2C3E50" },
          ticks: { font: { size: 8 }, maxRotation: 45, autoSkip: true, maxTicksLimit: 8 },
          grid: { display: false }
        },
        y: {
          title: { display: true, text: "Number of Invoices", font: { size: 10 }, color: "#2C3E50" },
          ticks: { font: { size: 8 }, stepSize: 1, precision: 0 },
          grid: { color: "rgba(0,0,0,0.04)" }
        }
      }
    }
  });
}

async function loadChart() {
  try {
    const monthNum = getMonthNumber(currentMonth);
    const yearNum = new Date().getFullYear();
    
    console.log(`Fetching distribution data for ${monthNum}/${yearNum}...`);
    
    const ownerParam = currentOwnerId ? `&owner_id=${currentOwnerId}` : "";
    const response = await fetch(`${ANALYTICS_API}/api/distribution?month=${monthNum}&year=${yearNum}${ownerParam}`);
    
    if (!response.ok) {
      console.error(`HTTP ${response.status}: ${response.statusText}`);
      showEmptyHistogram(`API error: ${response.status}`);
      updateModelStatusMessage(0, null, null, currentMonth);
      return;
    }
    
    const data = await response.json();
    console.log("Distribution data:", data);
    
    if (data.error) {
      console.error("API error:", data.error);
      showEmptyHistogram(data.error);
      updateModelStatusMessage(0, null, null, currentMonth);
      return;
    }
    
    if (data.message) {
      console.warn("API message:", data.message);
      showEmptyHistogram(data.message);
      updateModelStatusMessage(0, null, null, currentMonth);
      return;
    }
    
    if (data.hist_bins && Array.isArray(data.hist_bins) && data.hist_bins.length > 0 &&
        data.hist_counts && Array.isArray(data.hist_counts)) {
      
      buildHistChart(
        data.hist_bins,
        data.hist_counts,
        data.avg_actual,
        data.avg_predicted,
        data.total_bills
      );
      console.log(`Chart rendered successfully: ${data.total_bills || 0} electricity bills`);
    } else {
      console.warn("No distribution data for selected month");
      showEmptyHistogram(`No electricity bills for ${currentMonth} ${yearNum}`);
      updateModelStatusMessage(0, null, null, currentMonth);
    }
    
  } catch (error) {
    console.error("Failed to load chart data:", error);
    showEmptyHistogram("Connection error: " + error.message);
    updateModelStatusMessage(0, null, null, currentMonth);
  }
}