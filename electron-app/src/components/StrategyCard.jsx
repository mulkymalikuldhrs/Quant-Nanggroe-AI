import React from 'react';
function StrategyCard({title, value, subtitle, color='white'}) {
  return <div className="strategy-card"><h3>{title}</h3><div className="value" style={{color}}>{value}</div><div className="subtitle">{subtitle}</div></div>;
}
export default StrategyCard;