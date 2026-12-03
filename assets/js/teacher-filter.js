(() => {
  const TYPING_PAUSE = 400;

  function normalize(text) {
    return text
      .toLowerCase()
      .replace(/[’'`ʼ]/g, '')
      .replace(/\s+/g, ' ')
      .trim();
  }

  function initTeacherFilter(panel) {
    const root = document.getElementById(panel.dataset.teacherFilter);
    if (!root) return;

    const sections = Array.from(root.querySelectorAll('[data-team-group]'));
    const textField = panel.querySelector('[data-filter-field="text"]');
    const groupField = panel.querySelector('[data-filter-field="group"]');
    const resetButton = panel.querySelector('[data-filter-reset]');
    const status = panel.querySelector('[role="status"]');
    const countPeople = (rows) => new Set(Array.from(rows, (row) => row.dataset.name)).size;
    const total = countPeople(root.querySelectorAll('tr[data-name]'));

    let statusMessage = '';
    let pauseTimer = 0;

    function announce() {
      clearTimeout(pauseTimer);
      status.textContent = statusMessage;
    }

    function update() {
      const text = normalize(textField.value);
      const group = groupField.value;
      const isActive = Boolean(text || group);
      const shownRows = [];

      sections.forEach((section) => {
        const isInGroup = !group || section.dataset.teamGroup === group;
        let visible = 0;
        section.querySelectorAll('tr[data-name]').forEach((row) => {
          const matches = isInGroup && (!text || normalize(row.dataset.name).includes(text));
          row.hidden = !matches;
          if (matches) {
            visible += 1;
            shownRows.push(row);
          }
        });
        section.hidden = visible === 0;
      });

      const shown = countPeople(shownRows);

      resetButton.hidden = !isActive;
      statusMessage = isActive ? `Знайдено: ${shown} з ${total}` : `Усього педагогів у таблицях: ${total}`;
    }

    function updateNow() {
      update();
      announce();
    }

    textField.addEventListener('input', () => {
      update();
      clearTimeout(pauseTimer);
      pauseTimer = setTimeout(announce, TYPING_PAUSE);
    });
    groupField.addEventListener('change', updateNow);
    resetButton.addEventListener('click', () => {
      textField.value = '';
      groupField.value = '';
      updateNow();
      textField.focus();
    });

    panel.hidden = false;
  }

  document.querySelectorAll('[data-teacher-filter]').forEach(initTeacherFilter);
})();
