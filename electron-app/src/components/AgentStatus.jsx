import React from 'react';
import { Card, Tag, Statistic, Row, Col, Typography } from 'antd';
const { Text } = Typography;
export default function AgentStatus() {
  const a = [{name:'Council',c:8,d:'Debate and voting'},{name:'Researcher',c:12,d:'Market research'},{name:'Risk',c:5,d:'Risk management'},{name:'Trader',c:10,d:'Trade execution'},{name:'Strategy',c:15,d:'Strategy development'},{name:'Portfolio',c:5,d:'Portfolio optimization'},{name:'Execution',c:8,d:'Order execution'},{name:'Macro',c:8,d:'Macro analysis'}];
  return <Card title="AI Agent System" style={{height:'100%'}}><Row gutter={[16,16]}>{a.map(agent => <Col span={12} key={agent.name}><Card size="small" title={agent.name}><Statistic title="Active" value={agent.c} /><Tag color="green">Active</Tag><Text type="secondary" style={{fontSize:12}}>{agent.d}</Text></Card></Col>)}</Row></Card>;
}
