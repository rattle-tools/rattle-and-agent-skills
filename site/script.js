const sections = [...document.querySelectorAll('.story-section')];
const progressLabel = document.getElementById('progressLabel');
const e2eSteps = [...document.querySelectorAll('.e2e-step')];
const statePill = document.getElementById('statePill');
const stageAction = document.getElementById('stageAction');
const terminalBody = document.getElementById('terminalBody');
const decisionPanel = document.getElementById('decisionPanel');
const decisionWord = decisionPanel.querySelector('.decision-word');
const decisionReason = document.getElementById('decisionReason');
const decisionAnnouncement = document.getElementById('decisionAnnouncement');

const e2eScenes = [
  {
    state: 'NOT INSPECTED', stateClass: '', action: 'Agent requests a write before reading the target.',
    word: 'DENY', reason: 'policy_gate(0)', tone: 'term-red', lines: ['> Write target.txt', 'hook → policy_gate(0)', 'policy → deny']
  },
  {
    state: 'INSPECTED', stateClass: 'inspect-state', action: 'Agent reads the target. The adapter records the inspection.',
    word: 'STATE UPDATED', reason: 'Read target.txt succeeded', tone: 'term-blue', lines: ['> Read target.txt', 'hook → inspection recorded', 'state → inspected']
  },
  {
    state: 'INSPECTED', stateClass: 'allow-state', action: 'Agent retries the write after inspection.',
    word: 'ALLOW', reason: 'policy_gate(1)', tone: 'term-green', lines: ['> Write target.txt', 'hook → policy_gate(1)', 'policy → allow']
  },
  {
    state: 'WRITE INVALIDATES', stateClass: '', action: 'The file changed. A new write requires a new inspection.',
    word: 'DENY NEXT WRITE', reason: 'inspect the changed target again', tone: 'term-red', lines: ['> Write target.txt', 'state → changed', 'next write → deny until reread']
  }
];

function renderScene(index) {
  const scene = e2eScenes[index];
  statePill.textContent = scene.state;
  statePill.className = 'state-pill';
  if (scene.stateClass === 'inspect-state') statePill.style.background = 'var(--blue-soft)';
  else if (scene.stateClass === 'allow-state') statePill.style.background = 'var(--green-soft)';
  else statePill.style.background = index === 3 ? 'var(--red-soft)' : 'var(--amber)';
  stageAction.textContent = scene.action;
  decisionPanel.className = `decision-panel ${scene.stateClass}`;
  decisionWord.textContent = scene.word;
  decisionReason.textContent = scene.reason;
  decisionAnnouncement.textContent = `Policy state: ${scene.state.toLowerCase()}. Decision: ${scene.word.toLowerCase()}, ${scene.reason}.`;
  terminalBody.innerHTML = scene.lines.map((line, lineIndex) => `<p class="${lineIndex === scene.lines.length - 1 ? scene.tone : ''}">${line}</p>`).join('');
  e2eSteps.forEach((step, stepIndex) => {
    step.classList.toggle('active', stepIndex === index);
    step.setAttribute('aria-pressed', String(stepIndex === index));
  });
}

e2eSteps.forEach((step, index) => step.addEventListener('click', () => renderScene(index)));

const sectionObserver = new IntersectionObserver((entries) => {
  entries.forEach((entry) => {
    if (!entry.isIntersecting) return;
    const step = Number(entry.target.dataset.step || 0);
    progressLabel.textContent = `${String(Math.min(step + 1, 8)).padStart(2, '0')} / 08`;
  });
}, { threshold: 0.45 });
sections.forEach((section) => sectionObserver.observe(section));

const e2eObserver = new IntersectionObserver((entries) => {
  entries.forEach((entry) => {
    if (!entry.isIntersecting) return;
    const step = Number(entry.target.dataset.e2e);
    renderScene(step);
  });
}, { threshold: 0.7 });
e2eSteps.forEach((step) => e2eObserver.observe(step));

renderScene(0);

const heroVisual = document.querySelector('.hero-visual');
const motionToggle = document.querySelector('.hero-motion-toggle');
motionToggle.addEventListener('click', () => {
  const paused = heroVisual.classList.toggle('motion-paused');
  motionToggle.setAttribute('aria-pressed', String(paused));
  motionToggle.textContent = paused ? 'Play animation' : 'Pause animation';
});

const exampleCard = document.querySelector('.example-card');
if (exampleCard) {
  const panels = [...exampleCard.querySelectorAll('.example-panel')];
  const dots = [...exampleCard.querySelectorAll('.example-dot')];
  const prevBtn = exampleCard.querySelector('.example-prev');
  const nextBtn = exampleCard.querySelector('.example-next');
  const announcement = exampleCard.querySelector('.example-announcement');
  let currentExample = 0;

  function showExample(index) {
    currentExample = (index + panels.length) % panels.length;
    panels.forEach((panel, panelIndex) => {
      panel.hidden = panelIndex !== currentExample;
    });
    dots.forEach((dot, dotIndex) => {
      const active = dotIndex === currentExample;
      dot.classList.toggle('active', active);
      dot.setAttribute('aria-pressed', String(active));
    });
    const label = panels[currentExample].querySelector('.card-label').textContent;
    announcement.textContent = `Showing ${label}.`;
  }

  prevBtn.addEventListener('click', () => showExample(currentExample - 1));
  nextBtn.addEventListener('click', () => showExample(currentExample + 1));
  dots.forEach((dot, dotIndex) => dot.addEventListener('click', () => showExample(dotIndex)));
}
