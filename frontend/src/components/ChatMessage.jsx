import { memo } from 'react';

const messageStyles = {
  user: {
    container: {
      display: 'flex',
      justifyContent: 'flex-end',
      marginBottom: '1rem',
    },
    bubble: {
      background: 'linear-gradient(135deg, rgba(0, 240, 255, 0.15), rgba(176, 38, 255, 0.1))',
      border: '1px solid rgba(0, 240, 255, 0.3)',
      borderRadius: '16px 16px 4px 16px',
      padding: '0.875rem 1.25rem',
      maxWidth: '75%',
      color: '#fff',
      fontSize: '0.95rem',
      lineHeight: '1.5',
    }
  },
  status: {
    container: {
      display: 'flex',
      justifyContent: 'flex-start',
      marginBottom: '0.75rem',
    },
    bubble: {
      background: 'rgba(255, 255, 255, 0.03)',
      border: '1px solid rgba(255, 255, 255, 0.06)',
      borderRadius: '16px 16px 16px 4px',
      padding: '0.75rem 1.125rem',
      maxWidth: '85%',
      color: 'rgba(255, 255, 255, 0.7)',
      fontSize: '0.875rem',
      lineHeight: '1.5',
    }
  },
  thinking: {
    container: {
      display: 'flex',
      justifyContent: 'flex-start',
      marginBottom: '0.5rem',
    },
    bubble: {
      background: 'rgba(255, 255, 255, 0.02)',
      border: '1px solid rgba(255, 255, 255, 0.04)',
      borderRadius: '16px 16px 16px 4px',
      padding: '0.625rem 1rem',
      maxWidth: '80%',
      color: 'rgba(255, 255, 255, 0.4)',
      fontSize: '0.85rem',
      fontStyle: 'italic',
      lineHeight: '1.5',
    }
  },
  negotiation: {
    container: {
      display: 'flex',
      justifyContent: 'flex-start',
      marginBottom: '0.5rem',
      paddingLeft: '1.5rem',
    },
    bubble: {
      background: 'rgba(176, 38, 255, 0.05)',
      border: '1px solid rgba(176, 38, 255, 0.15)',
      borderRadius: '12px 12px 12px 4px',
      padding: '0.625rem 1rem',
      maxWidth: '80%',
      color: 'rgba(255, 255, 255, 0.6)',
      fontSize: '0.85rem',
      lineHeight: '1.5',
    }
  },
  error: {
    container: {
      display: 'flex',
      justifyContent: 'flex-start',
      marginBottom: '0.75rem',
    },
    bubble: {
      background: 'rgba(255, 60, 60, 0.08)',
      border: '1px solid rgba(255, 60, 60, 0.25)',
      borderRadius: '16px 16px 16px 4px',
      padding: '0.75rem 1.125rem',
      maxWidth: '85%',
      color: 'rgba(255, 100, 100, 0.9)',
      fontSize: '0.875rem',
      lineHeight: '1.5',
    }
  },
  system: {
    container: {
      display: 'flex',
      justifyContent: 'center',
      marginBottom: '1rem',
    },
    bubble: {
      background: 'transparent',
      border: 'none',
      padding: '0.5rem 1rem',
      color: 'rgba(255, 255, 255, 0.35)',
      fontSize: '0.8rem',
      textAlign: 'center',
    }
  },
  report: {
    container: {
      display: 'flex',
      justifyContent: 'flex-start',
      marginBottom: '1.5rem',
    },
    bubble: {
      background: 'linear-gradient(135deg, rgba(0, 255, 136, 0.06), rgba(0, 240, 255, 0.04))',
      border: '1px solid rgba(0, 255, 136, 0.2)',
      borderRadius: '16px',
      padding: '1.5rem',
      maxWidth: '90%',
      width: '100%',
      color: 'rgba(255, 255, 255, 0.9)',
      fontSize: '0.9rem',
      lineHeight: '1.7',
    }
  }
};

function renderMarkdownLight(text) {
  if (!text) return '';
  // Bold
  let html = text.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  // Italic
  html = html.replace(/_(.+?)_/g, '<em>$1</em>');
  // Inline code
  html = html.replace(/`(.+?)`/g, '<code style="background:rgba(255,255,255,0.08);padding:0.1em 0.4em;border-radius:4px;font-size:0.85em">$1</code>');
  // Line breaks
  html = html.replace(/\n/g, '<br/>');
  return html;
}

function ReportCard({ content, data }) {
  return (
    <div>
      {data && (
        <div style={{
          display: 'flex', gap: '1rem', marginBottom: '1rem',
          flexWrap: 'wrap', paddingBottom: '1rem',
          borderBottom: '1px solid rgba(255,255,255,0.08)'
        }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
            <span style={{ color: 'rgba(255,255,255,0.35)', fontSize: '0.7rem', textTransform: 'uppercase', letterSpacing: '0.08em' }}>Agent</span>
            <span style={{ color: '#00FF88', fontWeight: 600, fontSize: '0.85rem' }}>{data.specialist}</span>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
            <span style={{ color: 'rgba(255,255,255,0.35)', fontSize: '0.7rem', textTransform: 'uppercase', letterSpacing: '0.08em' }}>Cost</span>
            <span style={{ color: '#00F0FF', fontWeight: 600, fontSize: '0.85rem' }}>{data.price?.toFixed(4)} ETH</span>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
            <span style={{ color: 'rgba(255,255,255,0.35)', fontSize: '0.7rem', textTransform: 'uppercase', letterSpacing: '0.08em' }}>Job ID</span>
            <span style={{ fontWeight: 600, fontSize: '0.85rem' }}>#{data.job_id}</span>
          </div>
        </div>
      )}
      <div style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
        {content}
      </div>
    </div>
  );
}

export const ChatMessage = memo(function ChatMessage({ message }) {
  const type = message.type || 'status';
  const style = messageStyles[type] || messageStyles.status;

  if (type === 'report') {
    return (
      <div style={style.container}>
        <div style={style.bubble}>
          <ReportCard content={message.content} data={message.data} />
        </div>
      </div>
    );
  }

  return (
    <div style={style.container}>
      <div
        style={style.bubble}
        dangerouslySetInnerHTML={{ __html: renderMarkdownLight(message.content) }}
      />
    </div>
  );
});
