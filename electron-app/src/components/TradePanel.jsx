import React, { useState, useEffect } from 'react';
import { Table, Button, Card, Typography, Space, Tag } from 'antd';

const { Title, Text } = Typography;

export default function TradePanel() {
  const [positions, setPositions] = useState([]);
  const [mt5Connected, setMt5Connected] = useState(false);

  useEffect(() => {
    fetch('http://localhost:3000/api/brokers')
      .then(r => r.json())
      .then(data => setMt5Connected(data.mt5?.connected || false));
  }, []);

  const columns = [
    { title: 'Symbol', dataIndex: 'symbol', key: 'symbol' },
    { title: 'Type', dataIndex: 'type', key: 'type', render: t => <Tag color="blue">{t}</Tag> },
    { title: 'Volume', dataIndex: 'volume', key: 'volume' },
    { title: 'Entry', dataIndex: 'entry', key: 'entry' },
    { title: 'SL', dataIndex: 'sl', key: 'sl' },
    { title: 'TP', dataIndex: 'tp', key: 'tp' },
    { title: 'PnL', dataIndex: 'pnl', key: 'pnl', render: p => <Text style={{ color: p >= 0 ? 'green' : 'red' }}>{p}</Text> },
  ];

  return (
    <Card title="Trading Panel" extra={<Tag color={mt5Connected ? 'green' : 'red'}>{mt5Connected ? 'MT5 Connected' : 'MT5 Disconnected'}</Tag>}>
      <Table columns={columns} dataSource={positions} rowKey="id" pagination={false} />
      <Space style={{ marginTop: 16 }}>
        <Button type="primary">Open Position</Button>
        <Button>Close Position</Button>
        <Button>Close All</Button>
      </Space>
    </Card>
  );
}
