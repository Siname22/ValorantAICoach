import { Directive } from '@angular/core';

/** Two or more native tab buttons with automatic activation and wrapping. */
@Directive({
  selector: '[appTacticalTabs]',
  standalone: true,
  host: { '(keydown)': 'move($event)' },
})
export class TacticalTabsDirective {
  move(event: KeyboardEvent): void {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (
      !(event.currentTarget instanceof HTMLElement) ||
      !(event.target instanceof HTMLButtonElement)
    )
      return;
    const tabs = Array.from(
      event.currentTarget.querySelectorAll<HTMLButtonElement>('button[role=tab]:enabled')
    );
    const index = tabs.indexOf(event.target);
    if (index < 0) return;
    const next = new Map([
      ['Home', 0],
      ['End', tabs.length - 1],
      ['ArrowRight', (index + 1) % tabs.length],
      ['ArrowLeft', (index + tabs.length - 1) % tabs.length],
    ]).get(event.key);
    if (next === undefined) return;
    event.preventDefault();
    tabs[next].focus();
    tabs[next].click();
  }
}
