import React from 'react';
import { PieChart, Pie, Cell, ResponsiveContainer } from 'recharts';
import useRiskStore from '../store/useRiskStore';

const RiskGauge = () => {
  const { selectedCustomer } = useRiskStore();

  if (!selectedCustomer) {
    return (
      <div className="flex items-center justify-center h-full p-8 text-gray-500 font-bold border-2 border-dashed rounded-lg min-h-[350px]">
        Select a customer from the sidebar to view their risk profile.
      </div>
    );
  }

  // 1. Bulletproof Parsing: Strip '%' strings, handle nulls, catch NaNs
  let rawScore = selectedCustomer?.Churn_Risk_Probability ?? 0;
  if (typeof rawScore === 'string') rawScore = rawScore.replace('%', '');
  
  let parsedScore = parseFloat(rawScore);
  const riskScore = isNaN(parsedScore) ? 0 : Math.round(parsedScore);

  const data = [
    { name: 'Risk', value: riskScore },
    { name: 'Safe', value: 100 - riskScore },
  ];

  const getRiskColor = (score) => {
    if (score < 40) return '#22c55e'; // Green
    if (score < 70) return '#eab308'; // Yellow
    return '#ef4444'; // Red
  };

  const riskColor = getRiskColor(riskScore);
  const EMPTY_COLOR = '#f3f4f6';

  return (
    <div className="flex flex-col items-center justify-center p-6 bg-white rounded-xl shadow-md border border-gray-200 w-full h-full min-h-[350px]">
      <div className="text-center mb-6">
        <h3 className="text-xl font-black text-gray-900 uppercase tracking-wide">Churn Risk</h3>
        <p className="text-sm font-semibold text-gray-500 font-mono">ID: {selectedCustomer.CustomerID || selectedCustomer.customer_id}</p>
      </div>
      
      <div className="relative" style={{ width: '100%', height: 300, minHeight: 300 }}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              cx="50%"
              cy="75%" 
              startAngle={180}
              endAngle={0}
              innerRadius="65%"
              outerRadius="90%"
              dataKey="value"
              stroke="none"
            >
              {/* 2. Strict Mapping: Prevents Recharts from bleeding colors on 0 values */}
              {data.map((entry, index) => (
                <Cell key={`cell-${index}`} fill={index === 0 ? riskColor : EMPTY_COLOR} />
              ))}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        
        <div className="absolute inset-0 flex items-end justify-center pb-4">
          <span className="text-6xl font-black" style={{ color: riskColor }}>
            {riskScore}%
          </span>
        </div>
      </div>
    </div>
  );
};

export default RiskGauge;
