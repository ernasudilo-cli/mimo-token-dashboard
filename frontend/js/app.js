/* MiMo Token Dashboard — Client-side JavaScript */

class TokenDashboard {
  constructor() {
    this.activeTab = 'overview';
    this.charts = {};
    this.init();
  }

  async init() {
    this.bindEvents();
    await this.loadOverview();
    await this.loadDailyChart();
    await this.loadModelChart();
    await this.loadRecentRequests();
    await this.loadAlerts();
    await this.loadPricing();
  }

  bindEvents() {
    document.querySelectorAll('.tab').forEach(tab => {
      tab.addEventListener('click', () => this.switchTab(tab.dataset.tab));
    });
  }

  switchTab(tab) {
    this.activeTab = tab;
    document.querySelectorAll('.tab').forEach(t => t.classList.toggle('active', t.dataset.tab === tab));
    document.querySelectorAll('.tab-content').forEach(c => c.style.display = c.id === `tab-${tab}` ? 'block' : 'none');
  }

  // ── API calls ──

  async loadOverview() {
    try {
      const [overview, keys] = await Promise.all([
        fetch('/api/analytics/overview?days=30').then(r => r.json()),
        fetch('/api/keys').then(r => r.json()),
      ]);

      document.getElementById('stat-requests').textContent = this.formatNumber(overview.total_requests);
      document.getElementById('stat-tokens').textContent = this.formatTokens(overview.total_tokens);
      document.getElementById('stat-cost').textContent = `$${overview.total_cost_usd.toFixed(2)}`;
      document.getElementById('stat-latency').textContent = `${overview.avg_latency_ms.toFixed(0)}ms`;
      document.getElementById('stat-success').textContent = `${overview.success_rate}%`;
      document.getElementById('stat-reasoning').textContent = this.formatTokens(overview.total_reasoning_tokens);
      document.getElementById('stat-prompt').textContent = this.formatTokens(overview.total_prompt_tokens);
      document.getElementById('stat-completion').textContent = this.formatTokens(overview.total_completion_tokens);
      document.getElementById('stat-keys').textContent = keys.length;
    } catch (err) {
      console.error('Failed to load overview:', err);
    }
  }

  async loadDailyChart() {
    try {
      const data = await fetch('/api/analytics/daily?days=30').then(r => r.json());
      const ctx = document.getElementById('daily-chart').getContext('2d');

      if (this.charts.daily) this.charts.daily.destroy();

      this.charts.daily = new Chart(ctx, {
        type: 'line',
        data: {
          labels: data.map(d => d.date.slice(5)),
          datasets: [
            {
              label: 'Tokens',
              data: data.map(d => d.tokens),
              borderColor: '#6c63ff',
              backgroundColor: 'rgba(108, 99, 255, 0.1)',
              fill: true,
              tension: 0.4,
              pointRadius: 3,
            },
            {
              label: 'Reasoning Tokens',
              data: data.map(d => d.reasoning_tokens),
              borderColor: '#00bcd4',
              backgroundColor: 'rgba(0, 188, 212, 0.1)',
              fill: true,
              tension: 0.4,
              pointRadius: 3,
            },
          ],
        },
        options: this.chartOptions('Tokens per Day'),
      });
    } catch (err) {
      console.error('Failed to load daily chart:', err);
    }
  }

  async loadModelChart() {
    try {
      const data = await fetch('/api/analytics/models?days=30').then(r => r.json());
      const ctx = document.getElementById('model-chart').getContext('2d');

      if (this.charts.model) this.charts.model.destroy();

      const colors = ['#6c63ff', '#00bcd4', '#4caf50', '#ff9800', '#ff5f57'];

      this.charts.model = new Chart(ctx, {
        type: 'doughnut',
        data: {
          labels: data.map(d => d.model),
          datasets: [{
            data: data.map(d => d.tokens),
            backgroundColor: colors.slice(0, data.length),
            borderColor: '#111128',
            borderWidth: 2,
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { position: 'bottom', labels: { color: '#7878a0', font: { size: 12 } } },
          },
        },
      });
    } catch (err) {
      console.error('Failed to load model chart:', err);
    }
  }

  async loadRecentRequests() {
    try {
      const data = await fetch('/api/requests?limit=20').then(r => r.json());
      const tbody = document.getElementById('requests-tbody');
      tbody.innerHTML = data.requests.map(r => `
        <tr>
          <td>${r.conversation_id ? r.conversation_id.slice(0, 8) + '...' : '-'}</td>
          <td>${r.model}</td>
          <td>${this.formatNumber(r.prompt_tokens)}</td>
          <td>${this.formatNumber(r.completion_tokens)}</td>
          <td>${this.formatNumber(r.reasoning_tokens)}</td>
          <td><strong>${this.formatNumber(r.total_tokens)}</strong></td>
          <td>${r.latency_ms}ms</td>
          <td>$${r.cost_usd.toFixed(4)}</td>
          <td><span class="badge ${r.status === 'success' ? 'badge-green' : 'badge-red'}">${r.status}</span></td>
        </tr>
      `).join('');
    } catch (err) {
      console.error('Failed to load requests:', err);
    }
  }

  async loadAlerts() {
    try {
      const data = await fetch('/api/alerts').then(r => r.json());
      const container = document.getElementById('alerts-list');

      if (data.length === 0) {
        container.innerHTML = '<p style="color:var(--dim);text-align:center;padding:2rem;">No active alerts</p>';
        return;
      }

      container.innerHTML = data.map(a => `
        <div class="alert-row ${a.type.includes('limit') ? 'error' : 'warning'}">
          <span class="alert-icon">${a.type.includes('limit') ? '🔴' : '⚠️'}</span>
          <span class="alert-msg">${a.message}</span>
          <span class="alert-time">${new Date(a.created_at).toLocaleString()}</span>
          <button class="btn btn-sm" onclick="dashboard.resolveAlert(${a.id})">Resolve</button>
        </div>
      `).join('');
    } catch (err) {
      console.error('Failed to load alerts:', err);
    }
  }

  async resolveAlert(id) {
    await fetch(`/api/alerts/${id}/resolve`, { method: 'POST' });
    await this.loadAlerts();
  }

  async loadPricing() {
    try {
      const data = await fetch('/api/pricing').then(r => r.json());
      const container = document.getElementById('pricing-cards');
      container.innerHTML = Object.entries(data).filter(([k]) => k !== 'default').map(([key, p]) => `
        <div class="stat-card">
          <div class="label">${p.name}</div>
          <div style="font-size:0.85rem;margin-top:8px;">
            <div>Input: <strong>$${p.input_per_1m}</strong>/1M tokens</div>
            <div>Output: <strong>$${p.output_per_1m}</strong>/1M tokens</div>
            <div>Reasoning: <strong>$${p.reasoning_per_1m}</strong>/1M tokens</div>
          </div>
        </div>
      `).join('');
    } catch (err) {
      console.error('Failed to load pricing:', err);
    }
  }

  // ── Helpers ──

  formatNumber(n) {
    if (!n) return '0';
    if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + 'M';
    if (n >= 1_000) return (n / 1_000).toFixed(1) + 'K';
    return n.toString();
  }

  formatTokens(n) {
    if (!n) return '0';
    if (n >= 1_000_000_000) return (n / 1_000_000_000).toFixed(2) + 'B';
    if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + 'M';
    if (n >= 1_000) return (n / 1_000).toFixed(1) + 'K';
    return n.toString();
  }

  chartOptions(title) {
    return {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { labels: { color: '#7878a0', font: { size: 12 } } },
      },
      scales: {
        x: { grid: { color: 'rgba(42, 42, 85, 0.5)' }, ticks: { color: '#7878a0' } },
        y: { grid: { color: 'rgba(42, 42, 85, 0.5)' }, ticks: { color: '#7878a0' } },
      },
    };
  }
}

const dashboard = new TokenDashboard();
