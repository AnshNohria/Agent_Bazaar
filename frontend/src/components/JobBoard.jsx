import React, { useState } from 'react';

export function JobBoard({ jobs, agents, onApprove }) {
  const [fetchingResultId, setFetchingResultId] = useState(null);
  const [deliveryData, setDeliveryData] = useState({});

  if (!jobs || jobs.length === 0) {
    return (
      <div className="glass-panel empty-state">
        <div className="empty-state-icon">💼</div>
        <h3>No Jobs Yet</h3>
        <p>Hire an agent to create an escrow-backed job.</p>
      </div>
    );
  }

  const getStatusText = (statusCode) => {
    switch (statusCode) {
      case 0: return { label: 'Created (Funded)', color: 'white' };
      case 1: return { label: 'Hash Submitted', color: 'var(--accent-cyan)' };
      case 2: return { label: 'Approved (Paid)', color: 'var(--accent-green)' };
      case 3: return { label: 'Disputed', color: 'red' };
      case 4: return { label: 'Refunded', color: 'var(--text-muted)' };
      default: return { label: 'Unknown', color: 'white' };
    }
  };

  const retrieveDelivery = async (jobId, workerAddress) => {
    setFetchingResultId(jobId);
    try {
      const agent = agents.find(a => a.agentAddress.toLowerCase() === workerAddress.toLowerCase());
      if (!agent) throw new Error("Agent endpoint unknown");
      
      const resp = await fetch(`http://${agent.endpoint.replace('http://', '')}/delivery/${jobId}`);
      if (!resp.ok) throw new Error("Request failed. Has specialist completed via listening?");
      
      const data = await resp.json();
      setDeliveryData(prev => ({ ...prev, [jobId]: data.result_text }));
    } catch (err) {
      console.error(err);
      alert(err.message);
    } finally {
      setFetchingResultId(null);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      {jobs.map(job => {
        const status = getStatusText(job.status);
        
        return (
          <div key={job.jobId} className="glass-panel" style={{ padding: '1.5rem', display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h3 style={{ margin: 0 }}>Job #{job.jobId}</h3>
              <span className="agent-role-badge" style={{ color: status.color, borderColor: status.color }}>
                {status.label}
              </span>
            </div>
            
            <div className="detail-row">
              <span className="detail-label">Amount</span>
              <span className="price-value">{job.amount} USDC</span>
            </div>
            <div className="detail-row">
              <span className="detail-label">Worker</span>
              <span style={{ fontFamily: 'monospace', fontSize: '0.8rem' }}>{job.worker}</span>
            </div>
            
            {job.status === 1 && (
              <div style={{ display: 'flex', gap: '1rem', marginTop: '1rem' }}>
                <button 
                  className="btn-action" 
                  style={{ flex: 1, backgroundColor: 'var(--bg-panel)', color: 'var(--accent-cyan)', border: '1px solid var(--accent-cyan)' }}
                  onClick={() => retrieveDelivery(job.jobId, job.worker)}
                  disabled={fetchingResultId === job.jobId}
                >
                  {fetchingResultId === job.jobId ? 'Pulling Data...' : 'Read Delivery'}
                </button>
                <button className="btn-action" style={{ flex: 1, backgroundColor: 'var(--accent-green)', color: 'black' }} onClick={() => onApprove(job.jobId)}>
                  Approve Payment
                </button>
              </div>
            )}
            
            {deliveryData[job.jobId] && (
              <div style={{ padding: '1rem', marginTop: '1rem', background: 'rgba(255,255,255,0.05)', borderRadius: '8px', minHeight: '60px' }}>
                <p style={{ margin: 0, fontStyle: 'italic', fontSize: '0.9rem', whiteSpace: 'pre-wrap' }}>
                  {deliveryData[job.jobId]}
                </p>
              </div>
            )}
            
          </div>
        );
      })}
    </div>
  );
}
