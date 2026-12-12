import React from 'react';
import { Progress, Card } from 'antd';

export default function RiskGauge({ risk = {} }) {
  return (
    <Card title="Risk Dashboard">
      <Progress percent={risk.dailyLoss || 0} status="active" color={{ '0%': '#52c41a', '100%': '#ff4d4f' }} />
      <Progress percent={risk.weeklyLoss || 0} status="active" />
      <Progress percent={(risk.maxDrawdown || 0) * 100} status="exception" />
    </Card>
  );
}
