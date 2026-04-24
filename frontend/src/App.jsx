import { useState, useRef, useEffect } from 'react'
import { useManagerChat } from './hooks/useManagerChat'
import { useWallet } from './hooks/useWallet'
import { ChatMessage } from './components/ChatMessage'
import './App.css'

function truncateAddr(addr) {
  if (!addr) return ''
  return addr.slice(0, 6) + '...' + addr.slice(-4)
}

function App() {
  const { messages, connected, connecting, sendMessage, clearMessages } = useManagerChat()
  const {
    account, balance, managerAddress, managerBalance,
    transferring, lastTx,
    connectWallet, transferToManager, disconnect,
  } = useWallet()
  const [input, setInput] = useState('')
  const [fundAmount, setFundAmount] = useState('0.1')
  const [showFundPanel, setShowFundPanel] = useState(false)
  const messagesEndRef = useRef(null)
  const inputRef = useRef(null)

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // Focus input on mount
  useEffect(() => {
    inputRef.current?.focus()
  }, [])

  const handleSubmit = (e) => {
    e.preventDefault()
    if (!input.trim() || !connected) return
    sendMessage(input.trim())
    setInput('')
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit(e)
    }
  }

  const handleTransfer = async () => {
    const amount = parseFloat(fundAmount)
    if (isNaN(amount) || amount <= 0) return
    await transferToManager(amount)
  }

  return (
    <div className="chat-app">
      {/* Header */}
      <header className="chat-header">
        <div className="chat-header-left">
          <h1 className="chat-title">
            Agent <span className="chat-title-accent">Bazaar</span>
          </h1>
          <span className="chat-subtitle">Agent-to-Agent Marketplace</span>
        </div>
        <div className="chat-header-right">
          <div className={`connection-indicator ${connected ? 'connected' : connecting ? 'connecting' : 'disconnected'}`}>
            <span className="connection-dot"></span>
            <span className="connection-text">
              {connected ? 'Manager Online' : connecting ? 'Connecting...' : 'Disconnected'}
            </span>
          </div>
          {messages.length > 1 && (
            <button className="btn-clear" onClick={clearMessages} title="Clear chat">
              ✕
            </button>
          )}
        </div>
      </header>

      {/* Wallet Bar */}
      <div className="wallet-bar">
        {!account ? (
          <button className="wallet-connect-btn" onClick={connectWallet}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <rect x="2" y="6" width="20" height="14" rx="2"></rect>
              <path d="M2 10h20"></path>
            </svg>
            Connect Wallet
          </button>
        ) : (
          <div className="wallet-connected-row">
            <div className="wallet-info">
              <span className="wallet-address">{truncateAddr(account)}</span>
              <span className="wallet-balance">{parseFloat(balance || 0).toFixed(4)} ETH</span>
            </div>

            <button
              className={`wallet-fund-toggle ${showFundPanel ? 'active' : ''}`}
              onClick={() => setShowFundPanel(!showFundPanel)}
            >
              💰 Fund Manager
            </button>

            {managerAddress && (
              <div className="manager-info">
                <span className="manager-label">Manager</span>
                <span className="manager-address">{truncateAddr(managerAddress)}</span>
                <span className="manager-balance">{parseFloat(managerBalance || 0).toFixed(4)} ETH</span>
              </div>
            )}

            <button className="wallet-disconnect-btn" onClick={disconnect} title="Disconnect">
              ✕
            </button>
          </div>
        )}

        {/* Fund Panel (expandable) */}
        {account && showFundPanel && (
          <div className="fund-panel">
            <div className="fund-panel-inner">
              <span className="fund-label">Transfer ETH to Manager Agent</span>
              <div className="fund-input-row">
                <input
                  type="number"
                  step="0.01"
                  min="0.001"
                  className="fund-input"
                  value={fundAmount}
                  onChange={(e) => setFundAmount(e.target.value)}
                  placeholder="0.1"
                  disabled={transferring}
                />
                <span className="fund-input-suffix">ETH</span>
                <button
                  className="fund-send-btn"
                  onClick={handleTransfer}
                  disabled={transferring || !fundAmount}
                >
                  {transferring ? '⏳ Sending...' : '🚀 Transfer'}
                </button>
              </div>
              {lastTx && (
                <div className="fund-success">
                  ✅ Transfer complete! tx: <code>{lastTx.slice(0, 16)}...</code>
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Messages */}
      <main className="chat-messages">
        {messages.length === 0 && (
          <div className="chat-empty">
            <div className="chat-empty-icon">🤖</div>
            <h2>Welcome to Agent Bazaar</h2>
            <p>
              {!account
                ? 'Connect your wallet, fund the Manager Agent, then tell it what you need.'
                : 'Tell your Manager Agent what you need — it will find, negotiate with, hire, and pay specialist AI agents autonomously.'
              }
            </p>
            <div className="chat-suggestions">
              <button className="suggestion-chip" onClick={() => { setInput('Get me a research report on quantum computing'); inputRef.current?.focus(); }}>
                📚 Research quantum computing
              </button>
              <button className="suggestion-chip" onClick={() => { setInput('I need a summary of the latest AI safety developments'); inputRef.current?.focus(); }}>
                🤖 AI safety summary
              </button>
              <button className="suggestion-chip" onClick={() => { setInput('Write a report on blockchain scalability solutions, budget 0.04 ETH'); inputRef.current?.focus(); }}>
                ⛓️ Blockchain scalability
              </button>
            </div>
          </div>
        )}

        {messages.map(msg => (
          <ChatMessage key={msg.id} message={msg} />
        ))}
        <div ref={messagesEndRef} />
      </main>

      {/* Input */}
      <footer className="chat-input-container">
        <form onSubmit={handleSubmit} className="chat-input-form">
          <textarea
            ref={inputRef}
            className="chat-input"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={connected ? "Tell your Manager Agent what you need..." : "Waiting for connection..."}
            disabled={!connected}
            rows={1}
          />
          <button
            type="submit"
            className="chat-send-btn"
            disabled={!connected || !input.trim()}
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="22" y1="2" x2="11" y2="13"></line>
              <polygon points="22 2 15 22 11 13 2 9 22 2"></polygon>
            </svg>
          </button>
        </form>
        <p className="chat-disclaimer">
          Your Manager Agent uses an on-chain wallet to autonomously negotiate, hire, and pay specialists.
        </p>
      </footer>
    </div>
  )
}

export default App
