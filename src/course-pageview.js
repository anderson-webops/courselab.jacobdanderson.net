(() => {
  const hostname = 'courselab.jacobdanderson.net';
  const collector = 'https://analytics.jacobdanderson.net/api/send';
  const url = document.currentScript?.dataset.pagePath;
  if (location.origin !== `https://${hostname}` || !url
      || navigator.globalPrivacyControl || navigator.doNotTrack === '1') return;

  const options = { credentials: 'omit', referrerPolicy: 'no-referrer', redirect: 'error' };
  fetch('/_courselab-analytics.json', options)
    .then(response => response.ok ? response.json() : null)
    .then(config => {
      const website = config?.websiteId;
      if (typeof website !== 'string'
          || !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(website)) return;
      return fetch(collector, {
        ...options,
        method: 'POST',
        keepalive: true,
        headers: {
          'Content-Type': 'application/json',
          'X-Umami-Hostname': hostname,
          'X-Umami-Website-Id': website,
        },
        body: JSON.stringify({ type: 'event', payload: { website, hostname, url } }),
      });
    })
    .catch(() => {});
})();
