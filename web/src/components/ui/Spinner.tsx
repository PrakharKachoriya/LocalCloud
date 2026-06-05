export function Spinner({ className }: { className?: string }) {
  return <div className={`animate-spin w-5 h-5 border-2 border-slate-300 border-t-orange-500 rounded-full ${className??''}`}/>
}
