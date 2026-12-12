import React, { useState, useEffect } from 'react';
import { Layout, Menu, Typography, Row, Col, Card, Statistic, Tag, Space, Table, Button, Spin, Alert } from 'antd';
import { DashboardOutlined, LineChartOutlined, SafetyOutlined, ThunderboltOutlined, SettingOutlined, RobotOutlined, MessageOutlined, BulbOutlined, GlobalOutlined, TradingOutlined } from '@ant-design/icons';
import TradePanel from './components/TradePanel';
import PnLChart from './components/PnLChart';
import RiskGauge from './components/RiskGauge';
import LERSAlert from './components/LERSAlert';
import Chatbot from './components/Chatbot';
import AgentStatus from './components/AgentStatus';
import Intelligence from './components/Intelligence';
const { Header, Content, Sider } = Layout;
const { Title, Text } = Typography;
const MENU_ITEMS = [
  { key: '1', icon: <DashboardOutlined />, label: 'Dashboard' },
  { key: '2', icon: <TradingOutlined />, label: 'Trading' },
  { key: '3', icon: <SafetyOutlined />, label: 'Risk' },
  { key: '4', icon: <ThunderboltOutlined />, label: 'LERS' },
  { key: '5', icon: <RobotOutlined />, label: 'Agents' },
  { key: '6', icon: <MessageOutlined />, label: 'Chatbot' },
  { key: '7', icon: <BulbOutlined />, label: 'Intelligence' },
  { key: '8', icon: <GlobalOutlined />, label: 'Market Data' },
  { key: '9', icon: <SettingOutlined />, label: 'Settings' },
];
const PAGE_MAP = { '5': AgentStatus, '6': Chatbot, '7': Intelligence };
export default function App() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState({ strategies: 0, pnl: 0, risk: '--', lers: '--', agents: 0, market: {}, portfolio: {} });
  const [activeMenu, setActiveMenu] = useState('1');
  useEffect(() => {
    const fetchData = async () => {
      try {
        const res = await fetch('http://localhost:3000/api/status');
        const status = await res.json();
        const pnl = await (await fetch('http://localhost:3000/api/pnl')).json();
        const risk = await (await fetch('http://localhost:3000/api/risk')).json();
        const lers = await (await fetch('http://localhost:3000/api/lers')).json();
        const agents = await (await fetch('http://localhost:3000/api/agents')).json();
        const market = await (await fetch('http://localhost:3000/api/market/data')).json();
        const portfolio = await (await fetch('http://localhost:3000/api/portfolio/status')).json();
        setData({ strategies: status.strategies, pnl: pnl.daily, risk: (risk.max_drawdown*100).toFixed(1)+'%', lers: lers.lastSignal+' ('+lers.pair+')', agents: agents.total, market, portfolio });
      } catch(e) { message.error('Connection failed'); }
      finally { setLoading(false); }
    };
    fetchData(); const iv = setInterval(fetchData, 5000); return () => clearInterval(iv);
  }, []);
  const columns = [
    { title: 'Pair', dataIndex: 'pair', key: 'pair' },
    { title: 'Bid', dataIndex: 'bid', key: 'bid' },
    { title: 'Spread', dataIndex: 'spread', key: 'spread' },
    { title: 'Regime', dataIndex: 'regime', key: 'regime', render: r => <Tag color={r==='trending'?'green':'blue'}>{r}</Tag> },
  ];
  const marketData = data.market ? Object.entries(data.market).map(([k,v]) => ({ pair: k, ...v })) : [];
  const ActivePage = PAGE_MAP[activeMenu];
  return (
    <Layout style={{minHeight:'100vh'}}>
      <Sider width={220} style={{background:'#001529'}}>
        <div style={{color:'white',padding:20,fontSize:20,fontWeight:'bold',borderBottom:'1px solid #333'}}><TradingOutlined /> QNA</div>
        <Menu theme="dark" defaultSelectedKeys={['1']} mode="inline" items={MENU_ITEMS} selectedKeys={[activeMenu]} onSelect={e => setActiveMenu(e.key)} />
      </Sider>
      <Layout>
        <Header style={{background:'#fff',padding:'0 24px',display:'flex',alignItems:'center',borderBottom:'1px solid #eee'}}>
          <Title level={4} style={{margin:0}}>QNA Trading Platform</Title>
          <Tag color="green" style={{marginLeft:16}}>{data.strategies} Strategies</Tag>
          <Tag color="blue" style={{marginLeft:8}}>{data.agents} Agents</Tag>
          <Tag color={data.lers!=='--'?'orange':'default'} style={{marginLeft:8}}>LERS: {data.lers}</Tag>
        </Header>
        <Content style={{padding:24,background:'#f0f2f5',overflow:'auto'}}>
          {loading ? <Spin size="large" style={{display:'block',margin:'100px auto'}} /> : ActivePage ? <ActivePage /> : (
            <>
              <Row gutter={[16,16]}>
                <Col span={6}><Card><Statistic title="Daily PnL" value={data.pnl} suffix="$" valueStyle={{color:data.pnl>=0?'#3f8600':'#cf1322'}} /></Card></Col>
                <Col span={6}><Card><Statistic title="Strategies" value={data.strategies} /></Card></Col>
                <Col span={6}><Card><Statistic title="Max Drawdown" value={data.risk} percent /></Card></Col>
                <Col span={6}><Card><Statistic title="LERS" value={data.lers} /></Card></Col>
              </Row>
              <Row gutter={[16,16]} style={{marginTop:16}}>
                <Col span={12}><Card title="Market Data" size="small"><Table dataSource={marketData} columns={columns} pagination={false} size="small" /></Card></Col>
                <Col span={12}><Card title="Portfolio"><Statistic title="Assets" value={data.portfolio.total_assets} suffix="$" /><br/><Text type="secondary">{data.portfolio.positions} positions</Text></Card></Col>
              </Row>
              <Row gutter={[16,16]} style={{marginTop:16}}>
                <Col span={12}><PnLChart /></Col>
                <Col span={12}><RiskGauge /></Col>
              </Row>
              <Row gutter={[16,16]} style={{marginTop:16}}>
                <Col span={24}><TradePanel /></Col>
              </Row>
              <Row gutter={[16,16]} style={{marginTop:16}}>
                <Col span={24}><LERSAlert /></Col>
              </Row>
            </>
          )}
        </Content>
      </Layout>
    </Layout>
  );
}
