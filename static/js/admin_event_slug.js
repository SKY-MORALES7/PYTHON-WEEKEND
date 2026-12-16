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

    // Lock / unlock Online Meeting URL input based on Workshop Type selection
    var workshopTypeSelect = document.getElementById('id_workshop_type');
    var meetingUrlInput = document.getElementById('id_meeting_url');
    if (workshopTypeSelect && meetingUrlInput) {
        function syncMeetingUrlState() {
            var isOnline = workshopTypeSelect.value === 'remote';
            meetingUrlInput.disabled = !isOnline;
            meetingUrlInput.style.opacity = isOnline ? '1' : '0.55';
            meetingUrlInput.style.cursor = isOnline ? '' : 'not-allowed';
            if (!isOnline) {
                meetingUrlInput.value = '';
            }
        }
        syncMeetingUrlState();
        workshopTypeSelect.addEventListener('change', syncMeetingUrlState);
    }
});
