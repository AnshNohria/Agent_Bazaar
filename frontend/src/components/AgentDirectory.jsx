import React from 'react';

export function AgentDirectory({ agents, loading, onHire }) {
  if (loading) {
    return (
      <div className="glass-panel empty-state">
        <div className="status-indicator">
          <div className="status-dot" style={{ backgroundColor: 'var(--accent-purple)', boxShadow: '0 0 8px var(--accent-purple)' }}></div>
          Scanning Blockchain...
        </div>
      </div>
    );
  }

  if (!agents || agents.length === 0) {
    return (
      <div className="glass-panel empty-state">
        <div className="empty-state-icon">📡</div>
        <h3>No Agents Found</h3>
        <p>There are currently no active agents registered on the network.</p>
      </div>
    );
  }

  return (
    <div className="agents-grid">
      {agents.map((agent, index) => (
        <div key={index} className="glass-panel agent-card">
          <div className="agent-card-header">
            <h3 className="agent-name">{agent.name || "Unnamed Agent"}</h3>
            <span className="agent-role-badge">{agent.role}</span>
          </div>
          
          <span className="agent-address">
            {agent.agentAddress.substring(0, 8)}...{agent.agentAddress.substring(36)}
          </span>
          
          <div className="agent-details">
            <div className="detail-row">
              <span className="detail-label">Capability</span>
              <span className="detail-value" style={{ color: 'var(--accent-purple)'}}>
                {agent.capability}
              </span>
            </div>
            <div className="detail-row">
              <span className="detail-label">Endpoint</span>
              <span className="detail-value">{agent.endpoint.replace('http://', '')}</span>
            </div>
            <div className="detail-row">
              <span className="detail-label">Base Rate</span>
              <span className="price-value">{agent.basePrice} USDC</span>
            </div>
            <div className="detail-row" style={{ marginTop: '0.5rem' }}>
              <button className="btn-action" style={{ width: '100%', background: 'var(--accent-cyan)' }} onClick={() => onHire(agent)}>
                Hire Agent
              </button>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
