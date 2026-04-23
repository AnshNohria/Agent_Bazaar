import React from 'react';

export function NetworkStatus({ account, factoryAddress, loading }) {
  return (
    <div className="glass-panel status-widget">
      <div className="status-row">
        <span className="status-label">Network</span>
        <div className="status-indicator">
          {loading ? (
            <span style={{ color: 'var(--text-muted)' }}>Connecting...</span>
          ) : (
            <>
              <div className="status-dot"></div>
              Local Anvil (31337)
            </>
          )}
        </div>
      </div>
      
      <div className="status-row">
        <span className="status-label">Factory Contract</span>
        <span className="status-value" title={factoryAddress}>
          {factoryAddress 
            ? `${factoryAddress.substring(0, 6)}...${factoryAddress.substring(40)}` 
            : 'Not Connected'}
        </span>
      </div>

      {account && (
        <div className="status-row">
          <span className="status-label">Wallet</span>
          <span className="status-value" style={{ color: 'var(--accent-cyan)' }}>
            {`${account.substring(0, 6)}...${account.substring(38)}`}
          </span>
        </div>
      )}
    </div>
  );
}
