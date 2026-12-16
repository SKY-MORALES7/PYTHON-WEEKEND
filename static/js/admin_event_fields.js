(function () {
  function initEventAdminFields() {
    var titleInput = document.getElementById('id_title');
    var slugInput = document.getElementById('id_slug');
    var publishedCheckbox = document.getElementById('id_published');

    function slugify(text) {
      return text
        .toString()
        .toLowerCase()
        .trim()
        .replace(/\s+/g, '-')
        .replace(/[^\w\-]+/g, '')
        .replace(/\-\-+/g, '-')
        .replace(/^-+/, '')
        .replace(/-+$/, '');
    }

    if (titleInput && slugInput) {
      titleInput.addEventListener('input', function () {
        if (publishedCheckbox && publishedCheckbox.checked) {
          return;
        }
        var newSlug = slugify(titleInput.value);
        if (newSlug) {
          slugInput.value = newSlug;
        }
      });
    }

    var workshopTypeSelect = document.getElementById('id_workshop_type');
    var meetingUrlInput = document.getElementById('id_meeting_url');
    var physicalConfigs = [
      { id: 'id_location', defaultHelp: '' },
      { id: 'id_venue_name', defaultHelp: 'e.g. Code Campus Nigeria, Floor 3' },
      { id: 'id_latitude', defaultHelp: 'GPS latitude — used on the event map page.' },
      { id: 'id_longitude', defaultHelp: 'GPS longitude — used on the event map page.' }
    ];

    function setHelpText(el, text) {
      if (!el) return;
      var container = el.closest('.form-row') || el.parentElement;
      if (!container) return;
      var helpEl = container.querySelector('.help, div.help, p.help');
      if (!helpEl && text) {
        helpEl = document.createElement('div');
        helpEl.className = 'help';
        if (el.parentElement) {
          el.parentElement.appendChild(helpEl);
        }
      }
      if (helpEl) {
        helpEl.textContent = text;
        helpEl.style.display = text ? '' : 'none';
      }
    }

    function applyFieldState(el, enabled, helpMessage) {
      if (!el) return;
      el.disabled = !enabled;
      if (enabled) {
        el.removeAttribute('disabled');
        el.removeAttribute('readonly');
        el.style.backgroundColor = '#ffffff';
        el.style.color = '#16213e';
        el.style.opacity = '1';
        el.style.cursor = 'text';
      } else {
        el.setAttribute('disabled', 'disabled');
        el.value = '';
        el.style.backgroundColor = '#e2e8f0';
        el.style.color = '#64748b';
        el.style.opacity = '0.75';
        el.style.cursor = 'not-allowed';
      }
      if (typeof helpMessage === 'string') {
        setHelpText(el, helpMessage);
      }
    }

    if (workshopTypeSelect) {
      function syncWorkshopFieldsState() {
        var isOnline = workshopTypeSelect.value === 'remote';

        applyFieldState(
          meetingUrlInput,
          isOnline,
          isOnline
            ? 'Enter meeting URL if you chose to host this online (e.g. Zoom, Google Meet, or Microsoft Teams link).'
            : 'Disabled because this workshop is set to In-Person. Switch Workshop type to Online / Remote to enter a meeting URL.'
        );

        physicalConfigs.forEach(function (cfg) {
          var el = document.getElementById(cfg.id);
          applyFieldState(
            el,
            !isOnline,
            isOnline
              ? 'Disabled because this workshop is hosted Online / Remote. Use Online meeting URL instead.'
              : cfg.defaultHelp
          );
        });
      }

      syncWorkshopFieldsState();
      workshopTypeSelect.addEventListener('change', syncWorkshopFieldsState);
    } else {
      // Organizer view where workshop_type is read-only: style any server-disabled fields clearly
      [meetingUrlInput].concat(
        physicalConfigs.map(function (c) { return document.getElementById(c.id); })
      ).forEach(function (el) {
        if (el && el.disabled) {
          el.style.backgroundColor = '#e2e8f0';
          el.style.color = '#64748b';
          el.style.opacity = '0.75';
          el.style.cursor = 'not-allowed';
        }
      });
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initEventAdminFields);
  } else {
    initEventAdminFields();
  }
})();
