import { ChangeDetectionStrategy, Component, DOCUMENT, afterRenderEffect, inject, signal } from '@angular/core';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { DemoLangService } from './demo-lang.service';
import { DemoSkipLinkComponent } from './demo-skip-link.component';

@Component({
  selector: 'app-demo-root',
  standalone: true,
  imports: [RouterOutlet, RouterLink, RouterLinkActive, DemoSkipLinkComponent],
  templateUrl: './demo-root.component.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoRootComponent {
  private readonly router = inject(Router);
  private readonly doc = inject(DOCUMENT);
  readonly i18n = inject(DemoLangService);
  readonly mobileMenuOpen = signal(false);

  readonly locales = ['en','es'] as const;
  readonly links = [
   { path:'/',en:'Overview',es:'Inicio' },
   { path:'/demo',en:'Interactive demo',es:'Demo interactiva' },
   { path:'/privacy',en:'Privacy',es:'Privacidad' },
   { path:'/terms',en:'Terms',es:'Condiciones' },
  ];

  constructor() {
    // Preserve the first Tab for the skip link. On in-page jumps focus the
    // requested section instead of returning to the route's main heading.
    let lastId: number | undefined;
    afterRenderEffect(() => {
      const current = this.router.lastSuccessfulNavigation();
      this.i18n.lang();
      const heading = this.doc.querySelector<HTMLElement>('main h1');
      if (!current || !heading) return;
      this.doc.title = (heading.textContent ?? '').trim() + ' · SiNaMe AI Coach';
      if (current.id === lastId) return;
      const fragment = current.finalUrl?.fragment;
      const target = fragment ? this.doc.getElementById(fragment) : heading;
      if (target && (lastId !== undefined || fragment)) {
        target.tabIndex = -1;
        target.focus({preventScroll: true});
      }
      lastId = current.id;
    });
  }

  toggleMobileMenu(): void {
    this.mobileMenuOpen.update((open) => !open);
  }

  closeMobileMenu(): void {
    this.mobileMenuOpen.set(false);
  }
}
