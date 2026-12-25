import { useRef, useState } from 'react';
import { i18n } from './i18n';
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

const IDEAS = [0, 1, 2, 3, 4];

const CATEGORIES = [
  { key: 'restaurants', Icon: Utensils, filter: { section: 'restaurants' }, image: 'restaurant' },
  { key: 'events', Icon: CalendarDays, filter: null, image: 'concert' },
  { key: 'activities', Icon: Footprints, filter: { section: 'activities' }, image: 'parc_ligue_arabe' },
  { key: 'things_to_do', Icon: Compass, filter: { section: 'things_to_do' }, image: 'habous' },
  { key: 'museums', Icon: Landmark, filter: { section: 'museums' }, image: 'musee_judaisme' },
  { key: 'cafes', Icon: Coffee, filter: { category: 'cafe' }, image: 'cafe' },
  { key: 'beaches_nature', Icon: Waves, filter: { categories: ['beach', 'park'] }, image: 'ain_diab' },
  { key: 'shopping', Icon: ShoppingBag, filter: { category: 'shopping' }, image: 'morocco_mall' },
];

const PLACES = [
  {
    key: 'place_0',
    captionKey: 'place_0_caption',
    image: 'skyline',
    filter: { place: { id: 'casa_04822', name: 'Mosque Hassan II, Casablanca, Morocco', lat: 33.595588, lon: -7.614443, zone: 'Casa Port/Centre', category: 'attraction' } },
  },
  {
    key: 'place_1',
    captionKey: 'place_1_caption',
    image: 'ain_diab',
    filter: { place: { id: 'casa_04120', name: 'Corniche', lat: 33.595793, lon: -7.677409, zone: 'Ain Diab', category: 'beach' } },
  },
  { key: 'place_2', captionKey: 'place_2_caption', image: 'habous', filter: { zone: 'Habous' } },
  {
    key: 'place_3',
    captionKey: 'place_3_caption',
    image: 'place_mohammed5',
    filter: { place: { id: 'casa_04079', name: 'Mohammed V Square', lat: 33.591272, lon: -7.618485, zone: 'Gauthier', category: 'attraction' } },
  },
];

const STEPS = ['step1', 'step2', 'step3'];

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
  const label = i18n(language, 'language', 'Language');
  return (
    <label className="cf-lang" title={label}>
      <Globe2 size={16} />
      <select
        aria-label={label}
        value={language}
        onChange={(e) => setLanguage(e.target.value)}
      >
        {['fr', 'en', 'ar', 'darija'].map((l) => (
          <option key={l} value={l}>
            {i18n(language, `lang_${l}`, l.toUpperCase())}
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
  const [solid, setSolid] = useState(false);
  const [menu, setMenu] = useState(false);
  const input = useRef(null);
  const rootRef = useRef(null);

  const tr = (key, fallback = '') => i18n(language, key, fallback);
  const htmlLang = language === 'ar' || language === 'darija' ? 'ar-MA' : language === 'en' ? 'en' : 'fr';
  const htmlDir = language === 'ar' || language === 'darija' ? 'rtl' : 'ltr';
  const dateLocale = { fr: 'fr-FR', en: 'en-GB', ar: 'ar-MA', darija: 'ar-MA' }[language] || 'en-GB';

  const go = (id) => {
    setMenu(false);
    document.getElementById(id)?.scrollIntoView();
  };
  const focusPlanner = () => {
    go('trip-search');
    input.current?.focus({ preventScroll: true });
  };

  const nav = [
    ['home', () => go('home')],
    ['explore', () => go('explore')],
    ['nav_restaurants', () => openPlanner({ section: 'restaurants' })],
    ['nav_activities', () => openPlanner({ section: 'activities' })],
    ['nav_events', () => go('events')],
    ['nav_museums', () => openPlanner({ section: 'museums' })],
    ['nav_planner', focusPlanner],
  ];

  return (
    <div className="cf" ref={rootRef} lang={htmlLang} dir={htmlDir}>
      <header className={'cf-header ' + (solid || menu ? 'solid' : '')}>
        <div className="cf-nav">
          <a href="#home" aria-label={tr('home_aria', 'Casa Fjib home')}>
            <Brand />
          </a>
          <nav aria-label={tr('main_nav_aria', 'Main navigation')} className={menu ? 'opened' : ''}>
            {nav.map(([key, act]) => (
              <button key={key} onClick={act}>
                {tr(key)}
              </button>
            ))}
          </nav>
          <Language {...{ language, setLanguage }} />
          <button className="cf-action top-action" onClick={focusPlanner}>
            {tr('plan_my_trip')} <ArrowUpRight size={16} />
          </button>
          <button
            className="cf-menu"
            aria-label={menu ? tr('close_menu', 'Close menu') : tr('open_menu', 'Open menu')}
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
            fetchpriority="high"
          />
          <div className="cf-inner cf-hero-body">
            <div className="cf-kicker">{tr('kicker', 'YOUR CITY. YOUR ADVENTURE.')}</div>
            <h1>
              Casablanca,
              <br />
              <em>{tr('hero_h1', 'beyond the ordinary.')}</em>
            </h1>
            <p>{tr('hero_p')}</p>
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
                  aria-label={tr('search_aria', 'Describe your ideal day in Casablanca')}
                  value={freeText}
                  onChange={(e) => setFreeText(e.target.value)}
                  placeholder={tr('search_placeholder')}
                />
              </label>
              <button className="cf-action">
                {tr('find_matches')} <ArrowRight size={17} />
              </button>
            </form>
            <div className="cf-ideas">
              {IDEAS.map((i) => {
                const label = tr(`idea_${i}`);
                return (
                  <button
                    key={i}
                    onClick={() => {
                      setFreeText(label);
                      if (!i) setBudgetMad(200);
                      input.current?.focus({ preventScroll: true });
                    }}
                  >
                    {label}
                  </button>
                );
              })}
            </div>
            <button className="cf-settings" onClick={() => openPlanner()}>
              <SlidersHorizontal size={15} /> {tr('settings')}
            </button>
          </div>
          <div className="cf-caption">
            <MapPin size={14} /> {tr('hero_caption')}
          </div>
        </section>
        <div className="cf-inner">
          <section id="explore" className="cf-section">
            <h2>{tr('discover_title')}</h2>
            <p>{tr('whatever')}</p>
            <div className="cf-categories">
              {CATEGORIES.map(({ key, Icon, filter, image }) => (
                <div key={key}>
                  {image && (
                    <img
                      loading="lazy"
                      alt=""
                      className="cf-cat-photo"
                      src={'/casa/' + image + '.webp'}
                    />
                  )}
                  <button onClick={() => (filter ? openPlanner(filter) : go('events'))}>
                    <Icon />
                    <strong>{tr(`category_${key}`)}</strong>
                    <ArrowUpRight size={14} />
                  </button>
                  {key === 'restaurants' && (
                    <div className="cf-meals">
                      {[
                        ['meal_breakfast_brunch', 'breakfast_brunch'],
                        ['meal_lunch_dinner', 'lunch_dinner'],
                      ].map(([labelKey, meal]) => (
                        <button
                          key={meal}
                          onClick={() => openPlanner({ ...filter, meal })}
                        >
                          {tr(labelKey)}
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
              <h2>{tr('discover_casablanca')}</h2>
              <button onClick={() => openPlanner()}>
                {tr('explore_all')} <ArrowRight size={16} />
              </button>
            </div>
            <div className="cf-places">
              {PLACES.map(({ key, captionKey, image, filter }) => (
                <button key={key} onClick={() => openPlanner(filter)}>
                  <img src={'/casa/' + image + '.webp'} loading="lazy" alt="" />
                  <span>
                    <small>{tr(captionKey)}</small>
                    <b>{tr(key)}</b>
                  </span>
                  <ArrowUpRight />
                </button>
              ))}
            </div>
          </section>
          <section className="cf-section">
            <h2>{tr('how_works')}</h2>
            <div className="cf-three">
              {STEPS.map((step, i) => (
                <article key={step}>
                  <small>0{i + 1}</small>
                  <h3>{tr(`${step}_title`)}</h3>
                  <p>{tr(`${step}_body`)}</p>
                </article>
              ))}
            </div>
          </section>
          <section id="events" className="cf-section">
            <h2>{tr('events_title')}</h2>
            <div aria-live="polite">
              {events?.error || health?.status === 'offline' ? (
                <p>{tr('events_unavailable')}</p>
              ) : !events ? (
                <p className="cf-loading">{tr('events_loading')}</p>
              ) : events.events?.length ? (
                <div className="cf-three">
                  {events.events.map((e, i) => (
                    <article key={i}>
                      <small>{eventDate(e, dateLocale)}</small>
                      <h3>{e.title}</h3>
                      <p>{[e.location, e.source].filter(Boolean).join(' · ')}</p>
                      {e.url && (
                        <a href={e.url} target="_blank" rel="noreferrer">
                          {tr('view_event')} ↗
                        </a>
                      )}
                    </article>
                  ))}
                </div>
              ) : (
                <p>{tr('events_no_events')}</p>
              )}
            </div>
          </section>
          <section className="cf-section">
            <h2>{tr('curated_title')}</h2>
            {trails.length ? (
              <div className="cf-three">
                {trails.map((trail) => (
                  <article key={trail.id}>
                    <small>
                      {trail.zone} · {trail.duration_min} min
                    </small>
                    <h3>{trail.title}</h3>
                    <p lang="fr">{trail.story_fr}</p>
                    <button onClick={() => selectTrail(trail)}>
                      {tr('explore_trail')} <ArrowRight size={16} />
                    </button>
                  </article>
                ))}
              </div>
            ) : (
              <p>{health ? tr('curated_unavailable') : tr('curated_loading')}</p>
            )}
          </section>
          <section className="cf-section cf-about" id="about">
            <h2>{tr('about_title')}</h2>
            <div>
              <h3>{tr('about_near5k')}</h3>
              <p>{tr('about_plan')}</p>
              <p>{tr('about_transport')}</p>
            </div>
          </section>
        </div>
        <section className="cf-cta">
          <h2>{tr('cta_title')}</h2>
          <p>{tr('cta_p')}</p>
          <button className="cf-action" onClick={focusPlanner}>
            {tr('start_exploring')} <Navigation size={16} />
          </button>
        </section>
      </main>
      <footer className="cf-inner">
        <Brand />
        <p>{tr('footer_tagline')}</p>
        <div>
          <a href="#explore">{tr('footer_explore')}</a>
          <button onClick={focusPlanner}>{tr('nav_planner')}</button>
          <a href="#about">{tr('footer_about')}</a>
          <Language {...{ language, setLanguage }} />
          <a href="/casa/credits.html">{tr('footer_credits')}</a>
        </div>
        <details>
          <summary>{tr('contact')}</summary>
          <p>{tr('correction')}</p>
        </details>
        <small>© {new Date().getFullYear()} Casa Fjib</small>
      </footer>
    </div>
  );
}
