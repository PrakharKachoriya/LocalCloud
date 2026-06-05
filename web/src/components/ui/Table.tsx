interface Props { headers: string[]; children: React.ReactNode; empty?: string }
export function Table({ headers, children, empty }: Props) {
  return (
    <div className="overflow-hidden">
      <table className="w-full">
        <thead className="bg-slate-50 border-b border-slate-100">
          <tr>{headers.map(h => <th key={h} className="th">{h}</th>)}</tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
      {!children && empty && <div className="py-12 text-center text-slate-400 text-sm">{empty}</div>}
    </div>
  )
}
export function Tr({ children, className }: { children: React.ReactNode; className?: string }) {
  return <tr className={`border-t border-slate-100 hover:bg-slate-50/70 transition-colors ${className??''}`}>{children}</tr>
}
