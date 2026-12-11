import React from 'react';
import { Line } from 'recharts';
import { Card } from 'antd';

export default function PnLChart({ data = [] }) {
  return (
    <Card title="PnL Chart">
      <Line data={data} xKey="date" yKey="pnl" stroke="#52c41a" strokeWidth={2} />
    </Card>
  );
}
