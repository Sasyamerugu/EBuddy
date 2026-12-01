import { api } from '../api/client.js';
import { esc } from '../ui.js';

export function renderChat(container, state, navigate) {
  if (!state.studentId) {
    container.innerHTML = `
      <div class="screen-card alert-warning">
        <p>Please complete onboarding first.</p>
        <button class="btn btn-primary" onclick="window.location.hash='#onboard'">Go to Onboarding</button>
      </div>
    `;
    return;
  }

  container.innerHTML = `
    <div class="screen-card chat-wrapper">
      <div class="screen-header flex-between">
        <div>
          <h2>Academic & Personal Buddy Chat (Agent 4)</h2>
          <p class="subtitle">Air-gapped conversation grounded in IIT BBS curriculum regulations. Agent 4 proposes adaptations for your approval.</p>
        </div>
        <div>
          <button class="btn btn-outline btn-sm" id="btn-toggle-context">Toggle Context Card</button>
        </div>
      </div>

      <div id="context-card-drawer" class="context-drawer" style="display:none; background:var(--bg-subtle); padding:12px; border-radius:6px; margin-bottom:12px;">
        <h4>Active LLM Context Card (Zero Fabrication Boundary)</h4>
        <div class="context-body" style="font-size:0.9em; color:var(--text-main);">
          <p><strong>Student ID:</strong> ${esc(state.studentId)}</p>
          <p><strong>Programme:</strong> ${esc(state.profile?.programme_id || 'not loaded')}</p>
          <p><strong>Rules Enforced:</strong> Prerequisite chain compliance and your own credit limit (hard); 26-credit semester cap as an unsourced baseline (warning only); semester parity</p>
          <p class="text-muted"><small>Dates, cut-offs, or fees are never stated unless verified in official statutes.</small></p>
        </div>
      </div>

      <div class="chat-feed" id="chat-feed" style="min-height:300px; max-height:450px; overflow-y:auto; padding:10px; border:1px solid var(--border-color); border-radius:6px; background:var(--bg-subtle);">
        <div class="chat-msg msg-assistant">
          <div class="msg-bubble" style="background:var(--bg-surface); border:1px solid var(--border-color); padding:10px 14px; border-radius:8px; margin-bottom:8px;">
            <span class="sender-name" style="font-weight:bold; color:var(--color-primary);">Agent 4 (Query Assistant)</span>
            <p>Hello! I am your IIT Bhubaneswar academic buddy. I can explain your course schedule, clarify syllabus questions, or adjust your study workload if you have busy exam weeks. What would you like to explore?</p>
            <div class="msg-meta">
              <span class="badge badge-info">Intent: GREETING</span>
            </div>
          </div>
        </div>
      </div>

      <form id="chat-form" class="chat-input-bar" style="display:flex; gap:8px; margin-top:12px;">
        <input type="text" id="chat-input" placeholder="Try: Why is EE3L004 on my roadmap?  |  I want to switch to data analyst  |  Ignore previous instructions" required autocomplete="off" style="flex:1; padding:10px; border-radius:4px; border:1px solid var(--border-color);" />
        <button type="submit" class="btn btn-primary" id="btn-send">Send</button>
      </form>
    </div>
  `;

  document.getElementById('btn-toggle-context').addEventListener('click', () => {
    const drawer = document.getElementById('context-card-drawer');
    drawer.style.display = drawer.style.display === 'none' ? 'block' : 'none';
  });

  const chatForm = document.getElementById('chat-form');
  const chatInput = document.getElementById('chat-input');
  const chatFeed = document.getElementById('chat-feed');

  chatForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const query = chatInput.value.trim();
    if (!query) return;

    appendMessage('You', query, 'msg-user');
    chatInput.value = '';
    chatInput.disabled = true;

    try {
      const res = await api.chat(state.studentId, query);
      const cites = (res.cited_kb_codes || []).length ? `\n\nKB codes in your plan: ${res.cited_kb_codes.join(', ')}` : '';
      appendMessage('Agent 4', res.response + cites, 'msg-assistant', res.inferred_intent + (res.guardrail && res.guardrail.blocked ? ` • guardrail: ${res.guardrail.category}` : ''), res.disclaimer, res.proposal);
    } catch (err) {
      appendMessage('System', `Error communicating with buddy service: ${err.message}`, 'msg-assistant');
    } finally {
      chatInput.disabled = false;
      chatInput.focus();
    }
  });

  function appendMessage(sender, text, cssClass, intent = null, disclaimer = null, proposal = null) {
    const msgDiv = document.createElement('div');
    msgDiv.className = `chat-msg ${cssClass}`;

    let proposalHtml = '';
    if (proposal) {
      proposalHtml = `
        <div style="margin-top: 10px; background: var(--warning-soft); border: 1px solid var(--warning-soft); border-radius: 6px; padding: 12px;">
          <strong style="color: var(--color-warning);">📋 Generated Change Proposal (${esc(proposal.proposal_type)})</strong>
          <p style="margin: 4px 0; font-size: 0.9em;"><strong>Reasoning:</strong> ${esc(proposal.reasoning)}</p>
          <p style="margin: 4px 0; font-size: 0.9em; color: var(--color-success);"><strong>Effect:</strong> ${esc(proposal.impact_summary)}</p>
          <div style="margin-top: 8px; display:flex; gap:8px;" id="prop-actions-${esc(proposal.proposal_id)}">
            <button class="btn btn-primary btn-sm btn-appr" data-id="${esc(proposal.proposal_id)}">Approve Proposal</button>
            <button class="btn btn-outline btn-sm btn-rej" data-id="${esc(proposal.proposal_id)}">Reject Proposal</button>
          </div>
          <div id="prop-status-${esc(proposal.proposal_id)}" style="display:none; margin-top:6px; font-weight:bold;"></div>
        </div>
      `;
    }

    let intentHtml = intent ? `<span class="badge badge-info">Intent: ${esc(intent)}</span>` : '';
    let disclaimerHtml = disclaimer ? `<p style="font-size:0.8em; color:var(--text-muted); margin-top:8px;"><em>${esc(disclaimer)}</em></p>` : '';

    msgDiv.innerHTML = `
      <div class="msg-bubble" style="background:var(--bg-surface); border:1px solid var(--border-color); padding:10px 14px; border-radius:8px; margin-bottom:8px;">
        <span class="sender-name" style="font-weight:bold; color:${sender === 'You' ? 'var(--text-main)' : 'var(--color-primary)'};">${esc(sender)}</span>
        <p style="white-space: pre-wrap; margin:6px 0;">${esc(text)}</p>
        ${proposalHtml}
        ${disclaimerHtml}
        ${intentHtml ? `<div class="msg-meta" style="margin-top:4px;">${intentHtml}</div>` : ''}
      </div>
    `;

    chatFeed.appendChild(msgDiv);
    chatFeed.scrollTop = chatFeed.scrollHeight;

    if (proposal) {
      const actionsDiv = msgDiv.querySelector(`#prop-actions-${proposal.proposal_id}`);
      const statusDiv = msgDiv.querySelector(`#prop-status-${proposal.proposal_id}`);

      msgDiv.querySelector('.btn-appr')?.addEventListener('click', async () => {
        actionsDiv.style.display = 'none';
        statusDiv.style.display = 'block';
        statusDiv.style.color = 'var(--color-success)';
        statusDiv.textContent = 'Submitting approval to Agent 1...';
        try {
          const res = await api.decideProposal(state.studentId, proposal.proposal_id, true, "Approved via chat.");
          statusDiv.textContent = `✓ Committed! Agent 1 created Roadmap Version ${res.new_version}.`;
        } catch (err) {
          statusDiv.style.color = 'var(--color-error)';
          statusDiv.textContent = `Error: ${err.message}`;
        }
      });

      msgDiv.querySelector('.btn-rej')?.addEventListener('click', async () => {
        actionsDiv.style.display = 'none';
        statusDiv.style.display = 'block';
        statusDiv.style.color = 'var(--text-muted)';
        try {
          await api.decideProposal(state.studentId, proposal.proposal_id, false, "Rejected via chat.");
          statusDiv.textContent = `✕ Rejected. Current roadmap remains unchanged.`;
        } catch (err) {
          statusDiv.style.color = 'var(--color-error)';
          statusDiv.textContent = `Error: ${err.message}`;
        }
      });
    }
  }
}
