import React, { useState, useEffect } from 'react';
import { Alert, Card, Tag } from 'antd';

export default function LERSAlert() {
  const [signal, setSignal] = useState('');
  useEffect(() => {
    fetch('http://localhost:3000/api/lers').then(r => r.json()).then(d => setSignal(d.lastSignal));
  }, []);
  return (
    <Card title="LERS Alert">
      <Alert message={signal || 'Waiting for signal...'} type={signal === 'SHORT_CANDIDATE' ? 'warning' : 'info'} showIcon />
    </Card>
  );
}
