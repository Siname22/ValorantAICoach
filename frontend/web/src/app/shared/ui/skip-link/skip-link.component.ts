import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { LanguageService } from '../../../core/i18n/language.service';

@Component({
  selector: 'app-skip-link',
  standalone: true,
  template: `
    <a href="#main-content" class="skip-link" (click)="onSkipToContent($event)">
      {{ text }}
    </a>
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SkipLinkComponent {
  private readonly language = inject(LanguageService);
  get text() {
    return this.language.dictionary().app.skipLink;
  }

  onSkipToContent(event: MouseEvent): void {
    event.preventDefault();
    const mainEl = document.getElementById('main-content');
    if (mainEl) {
      if (!mainEl.hasAttribute('tabindex')) {
        mainEl.setAttribute('tabindex', '-1');
      }
      mainEl.focus();
      mainEl.scrollIntoView({ behavior: 'auto' });
    }
  }
}
