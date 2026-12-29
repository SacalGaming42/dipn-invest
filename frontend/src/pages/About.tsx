import { Link } from 'react-router-dom'

const TEAM = [
  {
    name: 'Luke Sacal',
    role: 'Co-fondator · Produs & Strategie',
    bio: 'Vizionar al proiectului, Luke coordonează direcția de produs și parteneriatele strategice.',
  },
  {
    name: 'Cristi Andrei',
    role: 'Co-fondator · Inginerie',
    bio: 'Arhitect principal al platformei, Cristi conduce dezvoltarea full-stack și infrastructura.',
  },
  {
    name: 'Membru echipă',
    role: 'Design & UX',
    bio: 'Responsabil cu experiența vizuală și interfața utilizatorilor DIPN&Invest.',
  },
  {
    name: 'Membru echipă',
    role: 'Date & Analiză',
    bio: 'Gestionează pipeline-ul de date BVB, indicatorii tehnici și modelele de risc.',
  },
]

function About() {
  return (
    <main className="about-page">
      {/* Hero */}
      <section className="about-hero">
        <div className="kicker">Misiunea noastră</div>
        <h1>
          Investiții la <em>îndemâna</em> oricui
        </h1>
        <p className="about-lead">
          DIPN&amp;Invest a luat naștere dintr-o frustrare simplă: piața de capital românească
          (BVB) merită o platformă de cercetare și educație cu adevărat modernă — în română,
          construită pentru investitorul de zi cu zi, nu pentru trader-ul profesionist.
        </p>
      </section>

      {/* Mission blocks */}
      <section className="about-mission">
        <div className="about-mission-card">
          <div className="about-mission-icon">
            <svg viewBox="0 0 24 24" width="32" height="32">
              <path d="M3 3v18h18" /><polyline points="7 14 11 10 15 13 21 6" />
            </svg>
          </div>
          <h3>Date reale BVB</h3>
          <p>Cotații, grafice OHLC, volume și indicatori tehnici direct de la Bursa de Valori București — fără aproximații.</p>
        </div>
        <div className="about-mission-card">
          <div className="about-mission-icon">
            <svg viewBox="0 0 24 24" width="32" height="32">
              <path d="M4 19V6a2 2 0 0 1 2-2h14v15" /><path d="M6 17h14" />
            </svg>
          </div>
          <h3>Educație financiară</h3>
          <p>Module video și text, quiz-uri și glosar cu termeni — pentru că un investitor informat ia decizii mai bune.</p>
        </div>
        <div className="about-mission-card">
          <div className="about-mission-icon">
            <svg viewBox="0 0 24 24" width="32" height="32">
              <rect x="3" y="7" width="18" height="13" rx="1" /><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
            </svg>
          </div>
          <h3>Paper trading</h3>
          <p>Exersează strategii de investiție fără risc real, cu statistici complete și feedback instant.</p>
        </div>
      </section>

      {/* Team */}
      <section className="about-team">
        <div className="kicker">Oamenii din spate</div>
        <h2>Echipa <em>fondatoare</em></h2>
        <div className="about-team-grid">
          {TEAM.map((m) => (
            <div key={m.name} className="about-team-card">
              <div className="about-team-avatar">
                {m.name.charAt(0)}
              </div>
              <strong>{m.name}</strong>
              <span className="about-team-role">{m.role}</span>
              <p>{m.bio}</p>
            </div>
          ))}
        </div>
      </section>

      {/* CTA */}
      <section className="about-cta">
        <h2>Vrei să investești inteligent?</h2>
        <p>Încearcă DIPN&amp;Invest gratuit — fără card, fără comision.</p>
        <div className="about-cta-actions">
          <Link to="/register" className="btn btn--primary">Creează cont gratuit</Link>
          <Link to="/contact" className="btn btn--secondary">Ia legătura cu noi</Link>
        </div>
      </section>
    </main>
  )
}

export default About
