const TAPE_DATA = [
  { t: 'BET', p: 17842.30, c: 0.82, gain: true },
  { t: 'TLV', p: 28.40, c: 1.21, gain: true },
  { t: 'EL', p: 11.30, c: 0.71, gain: true },
  { t: 'H2O', p: 12.15, c: 0.49, gain: true },
  { t: 'SNP', p: 0.612, c: -0.33, gain: false },
  { t: 'FP', p: 2.084, c: -0.12, gain: false },
  { t: 'DIGI', p: 64.80, c: 0.94, gain: true },
  { t: 'M', p: 18.90, c: -0.21, gain: false },
  { t: 'BRD', p: 21.05, c: 0.34, gain: true },
  { t: 'TGN', p: 380.00, c: 0.00, gain: true },
]

function fmtRON(n: number, dec: number) {
  return n.toLocaleString('ro-RO', { minimumFractionDigits: dec, maximumFractionDigits: dec })
}

function TickerTape() {
  // Duplicate the data so the CSS animation can loop seamlessly.
  const items = [...TAPE_DATA, ...TAPE_DATA]
  return (
    <div className="tape" aria-label="Ticker BVB">
      <div className="tape-track">
        {items.map((x, i) => {
          const dec = x.p < 5 ? 3 : 2
          const sign = x.c > 0 ? '+' : ''
          return (
            <span key={i}>
              {x.t} <strong>{fmtRON(x.p, dec)}</strong>{' '}
              <span className={x.gain ? 'gain' : 'loss'}>
                {sign}
                {x.c.toFixed(2)}%
              </span>
            </span>
          )
        })}
      </div>
    </div>
  )
}

export default TickerTape
