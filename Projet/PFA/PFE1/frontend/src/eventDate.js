export function eventDate(event, locale = 'en-GB') {
  const formatter = new Intl.DateTimeFormat(locale, {
    day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
  });
  return formatter.formatRange(new Date(event.date), new Date(event.end_date || event.date));
}
