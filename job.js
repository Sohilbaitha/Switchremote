// Job page: a quick look at one job before the person opens the original listing.
(function () {
  var box = document.getElementById('jd');
  var SOURCE_SITES = { Remotive: 'https://remotive.com', Jobicy: 'https://jobicy.com', Himalayas: 'https://himalayas.app', 'Remote OK': 'https://remoteok.com' };
  var KEEP_DAYS = 14;
  var id = null;
  try { id = window.SR_JOB_ID || new URLSearchParams(location.search).get('id'); } catch (e) {}

  function jobId(j) {
    var h = 2166136261;
    for (var ch of j.url) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619); }
    return (h >>> 0).toString(36);
  }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function shortPlaces(j) {
    var all = j.countries.map(placeName);
    return (all.length > 4 ? all.slice(0, 3).concat((all.length - 3) + ' more countries') : all).join(', ');
  }
  // Long country lists stay short, with the full list one tap away
  function placesValue(j) {
    if (j.countries.length <= 4) return shortPlaces(j);
    var d = el('details', 'places');
    d.append(el('summary', null, shortPlaces(j)), el('span', null, j.countries.map(placeName).join(', ')));
    return d;
  }
  function placeName(x) { return x === 'Worldwide' ? 'Any country' : x === 'Asia' ? 'Asia-Pacific' : x; }
  function days(iso) { return Math.floor((Date.now() - new Date(iso)) / 864e5); }
  function postedText(iso) {
    var d = days(iso);
    return d <= 0 ? 'Today' : d === 1 ? 'Yesterday' : d + ' days ago';
  }
  function applyLabel(j) {
    if (j.source === 'Employer' || j.source === 'Company site') return 'Apply on the company site';
    return 'Apply on ' + j.source;
  }
  function relFor(j) { return j.source === 'Remote OK' ? 'noopener' : 'noopener noreferrer nofollow'; }
  function toast(msg) {
    var t = document.getElementById('toast');
    if (!t) { t = el('div', 'toast'); t.id = 'toast'; t.setAttribute('role', 'status'); document.body.append(t); }
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(t._h);
    t._h = setTimeout(function () { t.classList.remove('show'); }, 2200);
  }
  function avatar(j) {
    var av = el('div', 'av av-' + (parseInt(jobId(j), 36) % 3), (j.company || '?').trim().charAt(0).toUpperCase());
    if (j.logo) {
      var im = document.createElement('img');
      im.alt = ''; im.referrerPolicy = 'no-referrer'; im.hidden = true;
      im.onload = function () { if (im.naturalWidth > 1) { av.firstChild.remove(); im.hidden = false; av.className = 'av has-logo'; } else { im.remove(); } };
      im.onerror = function () { im.remove(); };
      av.append(im);
      im.src = j.logo;
    }
    return av;
  }
  function fact(dl, label, value) {
    if (!value) return;
    var d = el('div');
    d.append(el('dt', null, label));
    var dd = el('dd');
    dd.append(value);
    d.append(dd);
    dl.append(d);
  }

  function gone() {
    document.title = 'Job no longer listed | Switchremote';
    box.replaceChildren();
    box.append(el('h1', null, 'This job is no longer listed'));
    box.append(el('p', 'jd-lead', 'It has probably closed, or it passed our ' + KEEP_DAYS + '-day limit. New remote jobs for freshers come in every 6 hours.'));
    var a = el('a', 'apply', 'See the latest jobs');
    a.href = './';
    box.append(a);
  }

  function show(j, all) {
    // A job's own page already has a search-friendly title
    if (!window.SR_JOB_ID) document.title = (j.title + ' at ' + j.company).replace(/\s*[\u2013\u2014,]\s*/g, ' - ') + ' | Switchremote';
    box.replaceChildren();

    var back = el('a', 'jd-back', 'All jobs');
    back.href = './';
    box.append(back);

    var head = el('div', 'jd-head');
    var hb = el('div', 'jd-hb');
    hb.append(el('h1', null, j.title), el('p', 'company', j.company));
    head.append(avatar(j), hb);
    box.append(head);

    var tags = el('div', 'tags');
    if (days(j.posted) <= 0) tags.append(el('span', 'age new', 'New'));
    var remote = el('span', 'tag'); remote.append(el('i', 'sw'), 'Remote'); tags.append(remote);
    if (j.kind) tags.append(el('span', 'tag', j.kind));
    if (j.source === 'Employer') tags.append(el('span', 'tag tag-emp', 'Direct from employer'));
    box.append(tags);

    // Every job shows the same six boxes in the same order. What the source does not tell us says so.
    var dl = el('dl', 'facts');
    fact(dl, 'Location', placesValue(j));
    fact(dl, 'Job type', j.kind || 'See the listing');
    fact(dl, 'Pay', j.pay || 'See the listing');
    fact(dl, 'Posted', postedText(j.posted));
    fact(dl, 'Listed until', new Date(new Date(j.posted).getTime() + KEEP_DAYS * 864e5).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }));
    if (j.source === 'Employer') fact(dl, 'Source', 'Employer');
    else if (SOURCE_SITES[j.source]) {
      var s = el('a', null, j.source);
      s.href = SOURCE_SITES[j.source]; s.target = '_blank';
      s.rel = j.source === 'Remote OK' ? 'noopener' : 'noopener noreferrer';
      fact(dl, 'Source', s);
    } else fact(dl, 'Source', 'Careers page');
    box.append(dl);

    box.append(el('h2', null, 'About this job'));
    if (j.summary) box.append(el('blockquote', 'jd-sum', j.summary));
    box.append(el('p', 'jd-note', 'Open the original listing to read the full details, requirements and how to apply.'));

    var act = el('div', 'actions jd-actions');
    var apply = el('a', 'apply', applyLabel(j));
    apply.href = j.url; apply.target = '_blank'; apply.rel = relFor(j);
    apply.addEventListener('click', function () {
      if (window.track) track('apply_click', { job_title: j.title, company: j.company, source: j.source, country: j.countries.join(','), from: 'job_page' });
    });
    var share = el('button', 'ghost', 'Share');
    share.type = 'button';
    share.addEventListener('click', function () {
      var url = 'https://switchremote.world/' + (j.page || 'job.html?id=' + jobId(j));
      var text = j.title + ' at ' + j.company + ' (remote). Free remote jobs for freshers on Switchremote.';
      if (window.track) track('share_click', { job_title: j.title, company: j.company });
      if (navigator.share) { navigator.share({ title: j.title + ' | Switchremote', text: text, url: url }).catch(function () {}); return; }
      if (navigator.clipboard) navigator.clipboard.writeText(text + ' ' + url).then(function () { toast('Link copied. Paste it anywhere to share.'); }, function () { window.prompt('Copy this link:', url); });
      else window.prompt('Copy this link:', url);
    });
    var report = el('a', 'report', 'Report');
    report.href = 'mailto:contact@switchremote.world?subject=' + encodeURIComponent('Report a job: ' + j.title) +
      '&body=' + encodeURIComponent('Job: ' + j.title + ' at ' + j.company + '\nLink: ' + j.url + '\n\nWhat is wrong with this job?\n');
    // Save works the same as on the job list: kept only in this browser
    var KEY = 'sr-saved', ids = [];
    try { ids = JSON.parse(localStorage.getItem(KEY) || '[]'); } catch (e) {}
    var save = el('button', 'ghost save-btn');
    save.type = 'button';
    function mark() {
      var on = ids.indexOf(jobId(j)) > -1;
      save.textContent = on ? 'Saved' : 'Save';
      save.classList.toggle('on', on);
      save.setAttribute('aria-pressed', on);
    }
    mark();
    save.addEventListener('click', function () {
      var id = jobId(j), i = ids.indexOf(id);
      if (i > -1) { ids.splice(i, 1); toast('Removed from saved jobs.'); }
      else { ids.push(id); toast('Saved. Find it under Saved on the job list.'); if (window.track) track('save_job', { job_title: j.title, company: j.company }); }
      try { localStorage.setItem(KEY, JSON.stringify(ids)); } catch (e) {}
      mark();
    });
    act.append(apply, save, share, report);
    box.append(act);

    var tips = el('div', 'jd-tips');
    tips.append(el('h2', null, 'Before you apply'));
    var ul = el('ul');
    ['Read the full listing first. The employer decides the final requirements.',
     'Apply only on the page this button opens. We never collect applications ourselves.',
     'A real employer will never ask you to pay for a job, training or equipment.'].forEach(function (t) { ul.append(el('li', null, t)); });
    tips.append(ul);
    box.append(tips);

    var more = all.filter(function (x) {
      return x !== j && x.countries.some(function (c) { return j.countries.indexOf(c) > -1 || c === 'Worldwide'; });
    }).slice(0, 4);
    if (more.length) {
      box.append(el('h2', null, 'More remote jobs like this'));
      var ml = el('div', 'jd-more');
      more.forEach(function (x) {
        var a = el('a', 'jd-row');
        a.href = x.page || 'job.html?id=' + jobId(x);
        var t = el('span', 'jd-row-t');
        t.append(el('b', null, x.title), el('span', null, x.company + ' · ' + shortPlaces(x)));
        a.append(avatar(x), t);
        ml.append(a);
      });
      box.append(ml);
    }
    // Back to the full list for this job's country
    var UP = { India: 'remote-jobs-india.html', Philippines: 'remote-jobs-philippines.html', Indonesia: 'remote-jobs-indonesia.html',
      Vietnam: 'remote-jobs-vietnam.html', Malaysia: 'remote-jobs-malaysia.html', Thailand: 'remote-jobs-thailand.html' };
    var home = j.countries.filter(function (c) { return UP[c]; })[0];
    if (home) {
      var up = el('p', 'jd-up'), ua = el('a', null, 'Remote jobs for freshers in ' + (home === 'Philippines' ? 'the Philippines' : home));
      ua.href = UP[home];
      up.append(ua);
      box.append(up);
    }
    if (window.track) track('job_view', { job_title: j.title, company: j.company, source: j.source });
  }

  fetch('data/jobs.json?v=' + Date.now())
    .then(function (r) { return r.json(); })
    .then(function (d) {
      var all = d.jobs || [];
      var j = id ? all.find(function (x) { return jobId(x) === id; }) : null;
      if (j) show(j, all); else gone();
    })
    .catch(function () { box.replaceChildren(el('p', 'status', 'Could not load this job. Please try again later.')); });
})();
