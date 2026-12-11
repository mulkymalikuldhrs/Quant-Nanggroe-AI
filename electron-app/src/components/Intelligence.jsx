import React from 'react';
import { Card, Statistic, Row, Col, Tag, Typography, List } from 'antd';
const { Text } = Typography;
export default function Intelligence() {
  return <div style={{padding:24}}><Row gutter={[16,16]}><Col span={8}><Card title="Psychology"><Statistic title="Fear & Greed" value={58} suffix="/100" /><Tag color="orange">Moderate</Tag></Card></Col><Col span={8}><Card title="Forensic"><Statistic title="Risk" value="CLEAN" /><Tag color="green">OK</Tag></Card></Col><Col span={8}><Card title="Math"><Statistic title="Sharpe" value={1.52} /><Tag color="green">Excellent</Tag></Card></Col></Row><Card title="Signals" style={{marginTop:16}}><List itemLayout="horizontal" dataSource={[{t:'LERS',d:'SHORT on XAUUSD',s:'High'},{t:'Regime',d:'Trending',s:'Moderate'},{t:'COT',d:'Accumulation',s:'High'},{t:'Risk',d:'9 gates clear',s:'Critical'}]} renderItem={item => <List.Item><List.Item.Meta title={item.t} description={item.d} /><Tag color={item.s==='High'?'red':'blue'}>{item.s}</Tag></List.Item>} /></Card></div>;
}
