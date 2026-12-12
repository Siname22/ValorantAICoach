import { DOCUMENT } from '@angular/common';
import { Injectable, computed, inject, signal } from '@angular/core';

export type DemoLang = 'en' | 'es';

@Injectable({ providedIn: 'root' })
export class DemoLangService {
  private readonly doc = inject(DOCUMENT);
  readonly lang = signal<DemoLang>('en');
  readonly isEn = computed(() => this.lang() === 'en');

  constructor() {
    this.syncDocumentLang('en');
  }

  setLang(next: DemoLang): void {
    this.lang.set(next);
    this.syncDocumentLang(next);
  }

  toggle(): void {
    this.setLang(this.lang() === 'en' ? 'es' : 'en');
  }

  pick(en: string, es: string): string {
    return this.lang() === 'en' ? en : es;
  }

  private syncDocumentLang(lang: DemoLang): void {
    if (this.doc?.documentElement) {
      this.doc.documentElement.lang = lang;
    }
  }
}
