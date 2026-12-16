document.addEventListener('DOMContentLoaded', function() {
    var titleInput = document.getElementById('id_title');
    var slugInput = document.getElementById('id_slug');
    var publishedCheckbox = document.getElementById('id_published');

    function slugify(text) {
        return text.toString().toLowerCase().trim()
            .replace(/\s+/g, '-')           // Replace spaces with -
            .replace(/[^\w\-]+/g, '')       // Remove all non-word chars
            .replace(/\-\-+/g, '-')         // Replace multiple - with single -
            .replace(/^-+/, '')             // Trim - from start of text
            .replace(/-+$/, '');            // Trim - from end of text
    }

    if (titleInput && slugInput) {
        titleInput.addEventListener('input', function() {
            if (publishedCheckbox && publishedCheckbox.checked) {
                return; // Do not touch slug on published live events
            }
            var newSlug = slugify(titleInput.value);
            if (newSlug) {
                slugInput.value = newSlug;
            }
        });
    }

    // Lock / unlock Online Meeting URL vs physical Venue/Location/GPS fields based on Workshop Type
    var workshopTypeSelect = document.getElementById('id_workshop_type');
    var meetingUrlInput = document.getElementById('id_meeting_url');
    var physicalIds = ['id_location', 'id_venue_name', 'id_latitude', 'id_longitude'];

    function setInputEnabled(el, enabled) {
        if (!el) return;
        el.disabled = !enabled;
        el.style.opacity = enabled ? '1' : '0.55';
        el.style.cursor = enabled ? '' : 'not-allowed';
        if (!enabled) {
            el.value = '';
        }
    }

    if (workshopTypeSelect) {
        function syncWorkshopFieldsState() {
            var isOnline = workshopTypeSelect.value === 'remote';
            setInputEnabled(meetingUrlInput, isOnline);
            physicalIds.forEach(function(id) {
                setInputEnabled(document.getElementById(id), !isOnline);
            });
        }
        syncWorkshopFieldsState();
        workshopTypeSelect.addEventListener('change', syncWorkshopFieldsState);
    }
});
