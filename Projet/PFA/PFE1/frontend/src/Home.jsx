import { useEffect, useRef, useState } from 'react';
import {
  ArrowRight,
  ArrowUpRight,
  CalendarDays,
  Coffee,
  Compass,
  Footprints,
  Globe2,
  Landmark,
  MapPin,
  Menu,
  Navigation,
  ShoppingBag,
  SlidersHorizontal,
  Sparkles,
  Utensils,
  Waves,
  X,
} from 'lucide-react';
import '@fontsource-variable/manrope';
import './home.css';
import { eventDate } from './eventDate';

const ideas = [
  'A day in Casablanca for 200 MAD',
  'Romantic evening by the ocean',
  "Discover Casablanca\'s hidden gems",
  'Explore Art Deco architecture',
  'Best places to eat with friends',
];
const categories = [
  ['Restaurants', Utensils, { section: 'restaurants' }],
  ['Events', CalendarDays, null],
  ['Activities', Footprints, { section: 'activities' }],
  ['Things to do', Compass, { section: 'things_to_do' }],
  ['Museums & Culture', Landmark, { section: 'museums' }],
  ['Cafés', Coffee, { category: 'cafe' }],
  ['Beaches & Nature', Waves, { categories: ['beach', 'park'] }],
  ['Shopping', ShoppingBag, { category: 'shopping' }],
];
const categoryImages = {
  Restaurants: 'restaurant',
  Events: 'concert',
  'Things to do': 'habous',
  Cafés: 'cafe',
  Activities: 'parc_ligue_arabe',
  'Museums & Culture': 'musee_judaisme',
  Shopping: 'morocco_mall',
  'Beaches & Nature': 'ain_diab',
};
const places = [
  [
    'Hassan II Mosque',
    'Atlantic waterfront',
    'skyline',
    { place: {"id": "casa_04822", "name": "Mosque Hassan II, Casablanca, Morocco", "lat": 33.595588, "lon": -7.614443, "zone": "Casa Port/Centre", "category": "attraction"} },
  ],
  ['Ain Diab Corniche', 'Along the coast', 'ain_diab', { place: {"id": "casa_04120", "name": "Corniche", "lat": 33.595793, "lon": -7.677409, "zone": "Ain Diab", "category": "beach"} }],
  ['Quartier Habous', 'Heritage quarter', 'habous', { zone: 'Habous' }],
  [
    'Place Mohammed V',
    'Architecture & city life',
    'place_mohammed5',
    { place: {"id": "casa_04079", "name": "Mohammed V Square", "lat": 33.591272, "lon": -7.618485, "zone": "Gauthier", "category": "attraction"} },
  ],
];
const steps = [
  [
    'Tell us what you love',
    'Describe your interests, available time, and budget in your own words.',
  ],
  [
    'Let AI plan your adventure',
    'Build a route through real Casablanca locations that fits your time and budget.',
  ],
  [
    'Explore with confidence',
    'Follow your map with transport guidance, local recommendations, and audio stories.',
  ],
];
function Brand() {
  return (
    <span className="cf-brand">
      <span className="cf-mark">
        <Compass size={26} />
      </span>
      Casa Fjib<span className="cf-dot">.</span>
    </span>
  );
}
function Language({ language, setLanguage }) {
  return (
    <label className="cf-lang" title="Itinerary language">
      <Globe2 size={16} />
      <select
        aria-label="Itinerary language"
        value={language}
        onChange={(e) => setLanguage(e.target.value)}
      >
        {['fr', 'en', 'ar', 'darija'].map((l) => (
          <option key={l} value={l}>
            {l.toUpperCase()}
          </option>
        ))}
      </select>
    </label>
  );
}
export default function Home({
  openPlanner,
  freeText,
  setFreeText,
  language,
  setLanguage,
  generate,
  events,
  trails,
  health,
  selectTrail,
  setBudgetMad,
}) {
  const [solid, setSolid] = useState(false),
    [menu, setMenu] = useState(false);
  const input = useRef(null);
  useEffect(() => {
    const scroll = () => setSolid(window.scrollY > 30);
    scroll();
    window.addEventListener('scroll', scroll, { passive: true });
    return () => window.removeEventListener('scroll', scroll);
  }, []);
  const go = (id) => {
    setMenu(false);
    document.getElementById(id)?.scrollIntoView();
  };
  const focusPlanner = () => {
    go('trip-search');
    input.current?.focus({ preventScroll: true });
  };
  const nav = [
    ['Home', () => go('home')],
    ['Explore', () => go('explore')],
    ['Restaurants', () => openPlanner({ section: 'restaurants' })],
    ['Activities', () => openPlanner({ section: 'activities' })],
    ['Events', () => go('events')],
    ['Museums', () => openPlanner({ section: 'museums' })],
    ['AI Trip Planner', focusPlanner],
  ];
  return (
    <div className="cf" lang="en">
      <header className={'cf-header ' + (solid || menu ? 'solid' : '')}>
        <div className="cf-nav">
          <a href="#home" aria-label="Casa Fjib home">
            <Brand />
          </a>
          <nav aria-label="Main navigation" className={menu ? 'opened' : ''}>
            {nav.map(([name, act]) => (
              <button key={name} onClick={act}>
                {name}
              </button>
            ))}
          </nav>
          <Language {...{ language, setLanguage }} />
          <button className="cf-action top-action" onClick={focusPlanner}>
            Plan my trip <ArrowUpRight size={16} />
          </button>
          <button
            className="cf-menu"
            aria-label={menu ? 'Close menu' : 'Open menu'}
            aria-expanded={menu}
            onClick={() => setMenu(!menu)}
          >
            {menu ? <X /> : <Menu />}
          </button>
        </div>
      </header>
      <main>
        <section id="home" className="cf-hero">
          <img
            className="cf-sky"
            src="/casa/skyline.webp"
            alt=""
            fetchPriority="high"
          />
          <div className="cf-inner cf-hero-body">
            <div className="cf-kicker">YOUR CITY. YOUR ADVENTURE.</div>
            <h1>
              Casablanca,
              <br />
              <em>beyond the ordinary.</em>
            </h1>
            <p>
              Discover hidden gems, iconic landmarks, authentic food, and
              unforgettable experiences. Let AI create your perfect Casablanca
              adventure.
            </p>
            <form
              id="trip-search"
              className="cf-search"
              onSubmit={(e) => {
                e.preventDefault();
                generate();
              }}
            >
              <span className="cf-destination">
                <MapPin size={20} />
                <b>Casablanca</b>
              </span>
              <label>
                <Sparkles size={19} />
                <input
                  ref={input}
                  dir="auto"
                  required
                  maxLength={400}
                  aria-label="Describe your perfect day"
                  value={freeText}
                  onChange={(e) => setFreeText(e.target.value)}
                  placeholder="Tell us what your perfect day in Casablanca looks like..."
                />
              </label>
              <button className="cf-action">
                Find matches <ArrowRight size={17} />
              </button>
            </form>
            <div className="cf-ideas">
              {ideas.map((idea, i) => (
                <button
                  key={idea}
                  onClick={() => {
                    setFreeText(idea);
                    if (!i) setBudgetMad(200);
                    input.current?.focus({ preventScroll: true });
                  }}
                >
                  {idea}
                </button>
              ))}
            </div>
            <button className="cf-settings" onClick={() => openPlanner()}>
              <SlidersHorizontal size={15} /> Trip preferences
            </button>
          </div>
          <div className="cf-caption">
            <MapPin size={14} /> Hassan II Mosque · Casablanca, Morocco
          </div>
        </section>
        <div className="cf-inner">
          <section id="explore" className="cf-section">
            <h2>Find your kind of Casablanca</h2>
            <p>Whatever your mood, there's always something to discover.</p>
            <div className="cf-categories">
              {categories.map(([name, Icon, filter]) => (
                <div key={name}>
                  {categoryImages[name] && (
                    <img
                      loading="lazy"
                      alt=""
                      className="cf-cat-photo"
                      src={'/casa/' + categoryImages[name] + '.webp'}
                    />
                  )}
                  <button
                    onClick={() =>
                      filter ? openPlanner(filter) : go('events')
                    }
                  >
                    <Icon />
                    <strong>{name}</strong>
                    <ArrowUpRight size={14} />
                  </button>
                  {name === 'Restaurants' && (
                    <div className="cf-meals">
                      {[
                        ['Breakfast & Brunch', 'breakfast_brunch'],
                        ['Lunch & Dinner', 'lunch_dinner'],
                      ].map(([label, meal]) => (
                        <button
                          key={meal}
                          onClick={() => openPlanner({ ...filter, meal })}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>
          <section className="cf-section">
            <div className="cf-heading">
              <h2>Discover Casablanca</h2>
              <button onClick={() => openPlanner()}>
                Explore all places <ArrowRight size={16} />
              </button>
            </div>
            <div className="cf-places">
              {places.map(([name, caption, img, f]) => (
                <button key={name} onClick={() => openPlanner(f)}>
                  <img src={'/casa/' + img + '.webp'} loading="lazy" alt="" />
                  <span>
                    <small>{caption}</small>
                    <b>{name}</b>
                  </span>
                  <ArrowUpRight />
                </button>
              ))}
            </div>
          </section>
          <section className="cf-section">
            <h2>How Casa Fjib works</h2>
            <div className="cf-three">
              {steps.map(([title, body], i) => (
                <article key={title}>
                  <small>0{i + 1}</small>
                  <h3>{title}</h3>
                  <p>{body}</p>
                </article>
              ))}
            </div>
          </section>
          <section id="events" className="cf-section">
            <h2>Upcoming events</h2>
            <div aria-live="polite">
              {events?.error || health?.status === 'offline' ? (
                <p>The events calendar is currently unavailable.</p>
              ) : !events ? (
                <p className="cf-loading">Loading Casablanca’s calendar…</p>
              ) : events.events?.length ? (
                <div className="cf-three">
                  {events.events.map((e, i) => (
                    <article key={i}>
                      <small>{eventDate(e)}</small>
                      <h3>{e.title}</h3>
                      <p>
                        {[e.location, e.source].filter(Boolean).join(' · ')}
                      </p>
                      {e.url && (
                        <a href={e.url} target="_blank" rel="noreferrer">
                          View event details ↗
                        </a>
                      )}
                    </article>
                  ))}
                </div>
              ) : (
                <p>No upcoming events are listed.</p>
              )}
            </div>
          </section>
          <section className="cf-section">
            <h2>Curated experiences</h2>
            {trails.length ? (
              <div className="cf-three">
                {trails.map((t) => (
                  <article key={t.id}>
                    <small>
                      {t.zone} · {t.duration_min} min
                    </small>
                    <h3>{t.title}</h3>
                    <p lang="fr">{t.story_fr}</p>
                    <button onClick={() => selectTrail(t)}>
                      Explore trail <ArrowRight size={16} />
                    </button>
                  </article>
                ))}
              </div>
            ) : (
              <p>
                {health
                  ? 'Curated trails are currently unavailable.'
                  : 'Loading curated trails…'}
              </p>
            )}
          </section>
          <section className="cf-section cf-about" id="about">
            <h2>Why Casa Fjib?</h2>
            <div>
              <h3>Nearly 5,000 real places, one city.</h3>
              <p>
                Plan in French, Arabic, Darija or English. Casa Fjib builds a
                personal itinerary around your budget, the weather and your
                Halal preferences.
              </p>
              <p>
                Find real public transport stops, follow your interactive map
                and hear the stories behind the places you visit.
              </p>
            </div>
          </section>
        </div>
        <section className="cf-cta">
          <h2>Your next adventure is closer than you think.</h2>
          <p>Rediscover your city, one experience at a time.</p>
          <button className="cf-action" onClick={focusPlanner}>
            Start exploring Casablanca <Navigation size={16} />
          </button>
        </section>
      </main>
      <footer className="cf-inner">
        <Brand />
        <p>Your local guide to Casablanca.</p>
        <div>
          <a href="#explore">Explore</a>
          <button onClick={focusPlanner}>AI Trip Planner</button>
          <a href="#about">About Casa Fjib</a>
          <Language {...{ language, setLanguage }} />
          <a href="/casa/credits.html">Photo credits</a>
        </div>
        <details>
          <summary>Contact</summary>
          <p>
            For a correction to a place, open its itinerary stop and choose
            “Signaler erreur” to send feedback to Casa Fjib.
          </p>
        </details>
        <small>© {new Date().getFullYear()} Casa Fjib</small>
      </footer>
    </div>
  );
}
