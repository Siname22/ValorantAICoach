import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DemoLangService } from '../demo-lang.service';
import { DemoStateService } from '../demo-state.service';

@Component({
  selector: 'app-demo-progression',
  standalone: true,
  imports: [RouterLink],
  templateUrl: './demo-progression.component.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoProgressionComponent {
  readonly i18n = inject(DemoLangService);
  readonly state = inject(DemoStateService);

  narrativeText(raw: string): string {
    if (!this.i18n.isEn()) return raw;
    if (raw === 'Una sola ventana sintética no permite establecer una tendencia consolidada.') {
      return 'A single synthetic window cannot establish a consolidated trend.';
    }
    if (raw === 'Sin partidas sintéticas disponibles; no hay tendencia evaluable.') {
      return 'No synthetic matches available; no evaluable trend.';
    }
    return raw;
  }
}
