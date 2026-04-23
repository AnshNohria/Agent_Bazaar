import React, { useState } from 'react';

export function HireModal({ agent, onClose, onCreateJob, account }) {
  const [taskName, setTaskName] = useState('');
  const [topic, setTopic] = useState('');
  const [budget, setBudget] = useState(agent.basePrice);
  
  const [quote, setQuote] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  // Step 1: Request Quote from Specialist Off-Chain Server
  const getQuote = async () => {
    setLoading(true);
    try {
      const cleanEndpoint = agent.endpoint.replace('http://', '').replace('https://', '');
      const resp = await fetch(`http://${cleanEndpoint}/task`, {
        method: 'POST',
        headers: { 
          'Content-Type': 'application/json',
          'X-Manager-Address': account
        },
        body: JSON.stringify({
          task: taskName,
          topic: topic,
          max_budget: parseFloat(budget),
          manager_address: account
        })
      });

      if (resp.status === 402 || resp.status === 200) {
        const data = await resp.json();
        setQuote(data);
      } else {
        const text = await resp.text();
        throw new Error(`Server returned ${resp.status}: ${text}`);
      }
    } catch (err) {
      console.error("Exact fetch error:", err);
      setError(`Failed to reach agent: ${err.message}. (URL: http://${agent.endpoint}/task)`);
    } finally {
      setLoading(false);
    }
  };

  // Step 2: Accept Quote & Create Job
  const handleAccept = async () => {
    if (!quote) return;
    setLoading(true);
    try {
      // Create it on Chain
      await onCreateJob(agent.agentAddress, quote.price);
      onClose(); // Automatically close modal on successful job launch
    } catch (err) {
      console.error(err);
      setError("Failed to create on-chain Escrow job." + (err.message || ''));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={modalOverlayStyle}>
      <div className="glass-panel" style={modalStyle}>
        <h2>Hire {agent.name || 'Agent'}</h2>
        <p style={{ color: 'var(--text-muted)', marginBottom: '1.5rem' }}>
          Negotiate off-chain parameters before locking USDC.
        </p>
        
        {error && <div style={{ color: 'red', marginBottom: '1rem' }}>{error}</div>}

        {!quote ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <input 
              style={inputStyle} 
              placeholder="Task Type (e.g. summarize, research)"
              value={taskName}
              onChange={e => setTaskName(e.target.value)}
            />
            <input 
              style={inputStyle} 
              placeholder="Topic Details"
              value={topic}
              onChange={e => setTopic(e.target.value)}
            />
            <input 
              style={inputStyle} 
              type="number"
              placeholder={`Max Budget (Base: ${agent.basePrice})`}
              value={budget}
              onChange={e => setBudget(e.target.value)}
            />
            <button className="btn-connect" onClick={getQuote} disabled={loading || !taskName}>
              {loading ? 'Requesting...' : 'Request Quote'}
            </button>
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div style={{ padding: '1rem', background: 'rgba(0, 240, 255, 0.05)', borderRadius: '8px' }}>
              <p><strong>Quoted Price:</strong> <span style={{ color: 'var(--accent-cyan)'}}>{quote.price} USDC</span></p>
              <p><strong>Reasoning:</strong> {quote.reasoning || "Standard rate applied."}</p>
            </div>
            
            <button className="btn-action" onClick={handleAccept} disabled={loading} style={{ background: 'var(--accent-green)', color: '#000' }}>
              {loading ? 'Approving in MetaMask...' : 'Accept & Fund Escrow'}
            </button>
            <button className="btn-action" onClick={() => setQuote(null)} disabled={loading} style={{ background: 'transparent', color: 'var(--text-muted)', border: '1px solid var(--text-muted)' }}>
              Reject Quote
            </button>
          </div>
        )}
        
        <button onClick={onClose} style={{ marginTop: '1rem', background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer' }}>Cancel</button>
      </div>
    </div>
  );
}

const modalOverlayStyle = {
  position: 'fixed',
  top: 0, left: 0, right: 0, bottom: 0,
  backgroundColor: 'rgba(0,0,0,0.8)',
  display: 'flex',
  justifyContent: 'center',
  alignItems: 'center',
  zIndex: 1000
};

const modalStyle = {
  padding: '2rem',
  width: '100%',
  maxWidth: '450px',
  display: 'flex',
  flexDirection: 'column'
};

const inputStyle = {
  padding: '0.75rem',
  borderRadius: '8px',
  border: '1px solid var(--border-subtle)',
  background: 'rgba(255,255,255,0.05)',
  color: 'white',
  outline: 'none'
};
