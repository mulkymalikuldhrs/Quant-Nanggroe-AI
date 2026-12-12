import React, { useState } from 'react';
import { Card, Input, Button, List, Avatar, Typography, Space, Tag } from 'antd';
import { RobotOutlined, UserOutlined, SendOutlined } from '@ant-design/icons';
const { TextArea } = Input;
const { Text } = Typography;
export default function Chatbot() {
  const [messages, setMessages] = useState([{ role: 'bot', text: 'Hello! Ask QNA about trading, strategies, or market analysis.', time: new Date().toLocaleTimeString() }]);
  const [input, setInput] = useState('');
  const sendMessage = () => {
    if (!input.trim()) return;
    setMessages(prev => [...prev, { role: 'user', text: input, time: new Date().toLocaleTimeString() }]);
    setInput('');
    setTimeout(() => {
      const r = ['Analyzing market...', 'Risk: All 9 gates clear.', 'Win rate: 67%.', 'Market: Trending XAUUSD.'];
      setMessages(prev => [...prev, { role: 'bot', text: r[Math.floor(Math.random()*r.length)], time: new Date().toLocaleTimeString() }]);
    }, 1000);
  };
  return <Card title="QNA Chatbot" style={{height:'100%',display:'flex',flexDirection:'column'}}><List dataSource={messages} renderItem={msg => <List.Item><Space><Avatar icon={msg.role==='bot'?<RobotOutlined/>:<UserOutlined/>} style={{backgroundColor:msg.role==='bot'?'#1890ff':'#52c41a'}}/><div style={{flex:1}}><Text>{msg.text}</Text><br/><Text type="secondary" style={{fontSize:11}}>{msg.time}</Text></div></Space></List.Item>} style={{flex:1,overflow:'auto',marginBottom:16}} /><Space.Compact style={{width:'100%'}}><TextArea value={input} onChange={e=>setInput(e.target.value)} placeholder="Ask QNA anything..." autoSize={{minRows:2,maxRows:4}} /><Button type="primary" icon={<SendOutlined/>} onClick={sendMessage} /></Space.Compact></Card>;
}
