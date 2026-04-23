import { useState, useCallback, useRef, useEffect } from 'react';

const WS_URL = 'ws://127.0.0.1:8000/ws';

export function useManagerChat() {
  const [messages, setMessages] = useState([]);
  const [connected, setConnected] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const wsRef = useRef(null);
  const reconnectTimeoutRef = useRef(null);

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return;
    
    setConnecting(true);
    const ws = new WebSocket(WS_URL);
    wsRef.current = ws;

    ws.onopen = () => {
      setConnected(true);
      setConnecting(false);
      setMessages(prev => [...prev, {
        id: Date.now(),
        type: 'system',
        content: '🟢 Connected to Manager Agent. Type your request below.',
        timestamp: new Date(),
      }]);
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        setMessages(prev => [...prev, {
          id: Date.now() + Math.random(),
          type: data.type || 'status',
          content: data.content || '',
          data: data.data || null,
          timestamp: new Date(),
        }]);
      } catch (e) {
        console.error('Failed to parse WS message', e);
      }
    };

    ws.onclose = () => {
      setConnected(false);
      setConnecting(false);
      wsRef.current = null;
      // Auto-reconnect after 3s
      reconnectTimeoutRef.current = setTimeout(() => connect(), 3000);
    };

    ws.onerror = (err) => {
      console.error('WebSocket error', err);
      setConnecting(false);
    };
  }, []);

  const disconnect = useCallback(() => {
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
    }
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    setConnected(false);
  }, []);

  const sendMessage = useCallback((text) => {
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;

    // Add user message to chat
    setMessages(prev => [...prev, {
      id: Date.now(),
      type: 'user',
      content: text,
      timestamp: new Date(),
    }]);

    wsRef.current.send(JSON.stringify({ message: text }));
  }, []);

  const clearMessages = useCallback(() => {
    setMessages([]);
  }, []);

  // Auto-connect on mount
  useEffect(() => {
    connect();
    return () => disconnect();
  }, []);

  return {
    messages,
    connected,
    connecting,
    sendMessage,
    clearMessages,
    connect,
    disconnect,
  };
}
