import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

export default function PriceTrendChart({ points, formatPrice }) {
  return <ResponsiveContainer width="100%" height="100%">
    <LineChart data={points}>
      <CartesianGrid strokeDasharray="3 3" stroke="#eef0ef" />
      <XAxis dataKey="date" tick={{ fontSize: 11 }} />
      <YAxis domain={['auto', 'auto']} tick={{ fontSize: 11 }} />
      <Tooltip formatter={(value) => formatPrice(value)} />
      <Line type="monotone" dataKey="price" stroke="#176b4d" strokeWidth={3} dot={{ r: 3 }} />
    </LineChart>
  </ResponsiveContainer>
}
