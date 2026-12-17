document.addEventListener('DOMContentLoaded', function () {
  var $ = window.django && window.django.jQuery ? window.django.jQuery : null;
  if (!$) return;

  function toggleChoicesField(row) {
    var questionTypeSelect = $(row).find('select[id$="-question_type"]');
    var choicesFieldRow = $(row).find('.field-choices');
    if (questionTypeSelect.length > 0) {
      if (questionTypeSelect.val() === 'choices') {
        choicesFieldRow.show();
      } else {
        choicesFieldRow.hide();
      }
    }
  }

  function injectBuiltInBanner() {
    var group = $('#questions-group');
    if (!group.length || group.find('.pw-builtin-questions-note').length) return;
    var heading = group.find('h2').first();
    var noteHtml =
      '<div class="pw-builtin-questions-note" style="background:#fffbeb;border:1.5px solid #f59e0b;border-left:5px solid #f59e0b;padding:10px 14px;margin:8px 0 14px 0;font-size:13px;color:#78350f;line-height:1.5;">' +
      '<strong>Automatic Question Ordering:</strong> <strong>Question 1 (Full Name)</strong> and <strong>Question 2 (Email Address)</strong> are built-in required fields that are automatically created and always appear first on the application form (their position cannot be changed). Any custom questions you add below are automatically numbered starting from <strong>Question 3</strong>.' +
      '</div>';
    if (heading.length) {
      heading.after(noteHtml);
    } else {
      group.prepend(noteHtml);
    }
  }

  function renumberInlineQuestions() {
    var rows = $('#questions-group .inline-related').not('.empty-form');
    if (!rows.length) return;

    var hasExistingBuiltins = false;
    rows.each(function () {
      var titleInput = $(this).find('input[id$="-title"]');
      if (titleInput.length && titleInput.prop('disabled')) {
        hasExistingBuiltins = true;
      }
    });

    // When creating a brand-new Form, Full Name (#1) and Email Address (#2) are added on save,
    // so the first custom inline row starts at Question 3!
    var nextNum = hasExistingBuiltins ? 1 : 3;

    rows.each(function () {
      var $row = $(this);
      var $h3 = $row.find('h3').first();
      var titleInput = $row.find('input[id$="-title"]');
      var isLockedBuiltin = titleInput.length && titleInput.prop('disabled');
      var titleVal = (titleInput.val() || '').trim();
      var num = nextNum++;

      if (isLockedBuiltin) {
        $row.find('span.delete').hide();
        titleInput.css({ backgroundColor: '#e2e8f0', color: '#475569', cursor: 'not-allowed' });
      }

      if ($h3.length) {
        var $deleteSpan = $h3.find('span.delete').detach();
        var labelText = isLockedBuiltin
          ? 'Question ' + num + ' — ' + titleVal + ' (Built-in • Always #' + num + ')'
          : 'Question ' + num + (titleVal ? ' — ' + titleVal : '');
        $h3.empty().append($('<b/>').text(labelText));
        if ($deleteSpan.length && !isLockedBuiltin) {
          $h3.append(' ').append($deleteSpan);
        }
      }
    });
  }

  injectBuiltInBanner();

  $('.inline-related').each(function () {
    toggleChoicesField(this);
  });
  renumberInlineQuestions();

  $(document).on('change', 'select[id$="-question_type"]', function () {
    var row = $(this).closest('.inline-related');
    toggleChoicesField(row);
  });

  $(document).on('input', '#questions-group input[id$="-title"]', function () {
    renumberInlineQuestions();
  });

  $(document).on('formset:added formset:removed', function () {
    $('.inline-related').each(function () {
      toggleChoicesField(this);
    });
    renumberInlineQuestions();
  });
});
