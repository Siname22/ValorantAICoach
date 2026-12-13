import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { DemoLangService } from './demo-lang.service';

@Component({
  selector: 'app-demo-skip-link',
  standalone: true,
  template: `
    <a href="#main-content" class="skip-link" (click)="onSkipToContent($event)">
      {{ i18n.pick('Skip to main content', 'Saltar al contenido principal') }}
    </a>
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoSkipLinkComponent {
  readonly i18n = inject(DemoLangService);

  onSkipToContent(event: MouseEvent): void {
    event.preventDefault();
    const mainEl = document.getElementById('main-content');
    if (mainEl) {
      if (!mainEl.hasAttribute('tabindex')) {
        mainEl.setAttribute('tabindex', '-1');
      }
      mainEl.focus();
      mainEl.scrollIntoView({ behavior: 'instant' });
    }
  }
}
