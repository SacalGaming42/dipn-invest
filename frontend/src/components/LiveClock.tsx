import { useEffect, useState } from 'react'

function format(d: Date) {
  return d.toLocaleTimeString('ro-RO', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  })
}

function LiveClock() {
  const [time, setTime] = useState(() => format(new Date()))
  useEffect(() => {
    const id = setInterval(() => setTime(format(new Date())), 1000)
    return () => clearInterval(id)
  }, [])
  return <strong>{time}</strong>
}

export default LiveClock
