import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DemoLangService } from '../demo-lang.service';

@Component({
  selector: 'app-demo-intro',
  standalone: true,
  imports: [RouterLink],
  templateUrl: './demo-intro.component.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoIntroComponent {
  readonly i18n = inject(DemoLangService);
}
