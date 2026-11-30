// The Browse screen (everyone signed in, viewers too): look inside a SharePoint
// library or a OneDrive, and read the text of a presentation's slides. It reads
// and changes nothing here, so there is no Undo on this screen.
//
// Names, paths and addresses come from SharePoint, so every one goes through
// textContent. See the note at the top of dom.js.
//
// app.js does not know this screen. The line at the foot of the file starts it
// just before the sidebar is built (Nav.init), which is when a screen has to
// have un-hidden its section.
const SpBrowse = {
  // The text of the presentation showing in the Slide text card, for Copy text.
  slideText: "",

  async init( me ) {
    Dom.show( Dom.get( "sp-browse-panel" ) , true );
    Dom.onSubmit( Dom.get( "sp-find-form" ) , this.onList.bind( this ) );
    Dom.onPress( Dom.get( "sp-curl-button" ) , this.onCurl.bind( this ) );
    Dom.onPress( Dom.get( "sp-slides-copy" ) , this.onCopySlides.bind( this ) );
    Dom.get( "sp-slides-close" ).addEventListener( "click" , () => Dom.show( Dom.get( "sp-slides-card" ) , false ) );
    // The accounts and remotes may have changed on the other screens.
    window.addEventListener( "nav" , () => {
      if ( Nav.current() === "sp-browse" ) this.fillChoices();
    } );
    await this.fillChoices();
  },

  // What the form asks for, without the empty fields.
  params() {
    const params = { target: Dom.get( "sp-target" ).value.trim() };
    const account = Dom.get( "sp-account" ).value;
    const ext = Dom.get( "sp-ext" ).value.trim();
    if ( account !== "" ) params.account = account;
    if ( Dom.get( "sp-recursive" ).checked ) params.recursive = "true";
    if ( ext !== "" ) params.ext = ext;
    return params;
  },

  // A query string with every value encoded, so it also serves the curl line.
  query( params ) {
    const encode = ( value ) => encodeURIComponent( value ).replace( /[!'()*]/g , ( mark ) => "%" + mark.charCodeAt( 0 ).toString( 16 ).toUpperCase() );
    return Object.entries( params )
      .filter( ( entry ) => entry[ 1 ] !== undefined && entry[ 1 ] !== "" )
      .map( ( entry ) => encode( entry[ 0 ] ) + "=" + encode( String( entry[ 1 ] ) ) )
      .join( "&" );
  },

  // Only an https address is made a link: the text came from elsewhere.
  safeUrl( value ) {
    return typeof value === "string" && value.startsWith( "https://" ) ? value : "";
  },

  humanSize( bytes ) {
    const units = I18n.get( "sharepoint.size_units" ).split( "," );
    let value = Number( bytes ) || 0;
    let index = 0;
    while ( value >= 1024 && index < units.length - 1 ) {
      value /= 1024;
      index += 1;
    }
    const digits = index > 0 && value < 10 ? 1 : 0;
    return value.toLocaleString( undefined , { maximumFractionDigits: digits } ) + " " + units[ index ];
  },

  // The accounts for the select and the remotes for the badges. Both are
  // fetched first and swapped in whole, so nothing is empty in between.
  async fillChoices() {
    try {
      const [ accounts , remotes ] = await Promise.all( [
        Api.request( "/api/sp/accounts?limit=1000" ),
        Api.request( "/api/sp/remotes?limit=1000" ),
      ] );
      const select = Dom.get( "sp-account" );
      const chosen = select.value;
      Dom.swap( select , Dom.el( "option" , { text: I18n.get( "sharepoint.account_auto" ) , attrs: { value: "" } } ) ,
        ...accounts.accounts.map( ( account ) => Dom.el( "option" , { text: account.name , attrs: { value: account.name } } ) ) );
      if ( Array.from( select.options ).some( ( option ) => option.value === chosen ) ) select.value = chosen;

      Dom.swap( Dom.get( "sp-remote-badges" ) , ...remotes.remotes.map( ( remote ) => Dom.el( "button" , {
        class: "badge text-bg-secondary border-0",
        text: remote.name,
        attrs: { type: "button" , title: I18n.get( "sharepoint.remote_use" ).replace( "{name}" , () => remote.name ) , "data-no-track": "" },
        on: { click: () => {
          Dom.get( "sp-target" ).value = remote.name;
          Dom.get( "sp-target" ).focus( { preventScroll: true } );
        } },
      } ) ) );
      Dom.show( Dom.get( "sp-remotes-box" ) , remotes.remotes.length > 0 );
    } catch ( error ) {
      App.showError( error.message );
    }
  },

  async onList( event ) {
    event.preventDefault();
    await this.list( this.params() );
  },

  // The first page replaces the table; Load more adds the next ones for the
  // same parameters, which this closure keeps even if the form changes.
  async list( params ) {
    // One folder's contents show names (the heading says where); a listing of
    // everything below shows paths, since the rows come from many folders.
    this.showPaths = params.recursive === "true";
    const body = Dom.get( "sp-items-table" ).querySelector( "tbody" );
    const page = await Pager.load( "sp-items-table" , "items" ,
      ( offset ) => Api.request( "/api/sp/items?" + this.query( Object.assign( {} , params , offset ? { offset: offset } : {} ) ) ) ,
      ( item ) => body.appendChild( this.row( item ) ) );
    if ( !page ) return;
    const listing = Dom.get( "sp-listing-of" );
    const name = page.target.path || page.target.name;
    Dom.text( listing , name ? I18n.get( "sharepoint.listing_of" ).replace( "{name}" , () => name ) : "" );
    Dom.show( listing , Boolean( name ) );
    Dom.show( Dom.get( "sp-truncated" ) , page.truncated === true );
  },

  isPresentation( item ) {
    return !item.folder && /\.(pptx|pptm|ppsx|potx)$/i.test( item.name );
  },

  // A folder lists what is in it. Its address becomes the target, read with
  // the account that found it, so what is on screen says what is listed.
  pathCell( item ) {
    const label = ( this.showPaths ? item.path : item.name ) || item.name;
    if ( !item.folder || this.safeUrl( item.web_url ) === "" ) {
      return Dom.el( "td" , { class: "text-break" , children: [
        Dom.el( "i" , { class: "bi " + ( item.folder ? "bi-folder" : "bi-file-earmark" ) + " me-1" , attrs: { "aria-hidden": "true" } } ),
        Dom.el( "span" , { text: label } ),
      ] } );
    }
    return Dom.el( "td" , { class: "text-break" , children: [
      Dom.el( "button" , {
        class: "btn btn-link p-0 text-start text-break align-baseline",
        attrs: { type: "button" , "data-key": "sp-folder-" + item.item_id , "data-no-track": "" , title: I18n.get( "sharepoint.folder_open" ).replace( "{name}" , () => item.name ) },
        children: [
          Dom.el( "i" , { class: "bi bi-folder me-1" , attrs: { "aria-hidden": "true" } } ),
          Dom.el( "span" , { text: label } ),
        ],
        on: { click: () => this.openFolder( item ) },
      } ),
    ] } );
  },

  async openFolder( item ) {
    Dom.get( "sp-target" ).value = item.web_url;
    const select = Dom.get( "sp-account" );
    if ( Array.from( select.options ).some( ( option ) => option.value === item.account ) ) select.value = item.account;
    await this.list( this.params() );
  },

  row( item ) {
    const link = this.safeUrl( item.web_url );
    const open = link === "" ? Dom.el( "span" , { text: "" } ) : Dom.el( "a" , {
      attrs: {
        href: link,
        target: "_blank",
        rel: "noopener noreferrer",
        "aria-label": I18n.get( "sharepoint.open_link" ).replace( "{name}" , () => item.name ),
        title: I18n.get( "sharepoint.open_link" ).replace( "{name}" , () => item.name ),
        "data-no-track": "",
      },
      children: [ Dom.el( "i" , { class: "bi bi-box-arrow-up-right" , attrs: { "aria-hidden": "true" } } ) ],
    } );
    const slides = this.isPresentation( item ) ? Dom.el( "button" , {
      class: "btn btn-sm btn-outline-secondary text-nowrap",
      text: I18n.get( "sharepoint.slide_button" ),
      attrs: { type: "button" , "data-no-track": "" },
      on: { click: () => this.onSlides( item ) },
    } ) : null;
    return Dom.el( "tr" , { children: [
      this.pathCell( item ),
      Dom.el( "td" , { class: "text-nowrap" , text: this.humanSize( item.size ) } ),
      Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( item.modified , "" ) ] } ),
      Dom.el( "td" , { children: [ open ] } ),
      Dom.el( "td" , { children: slides ? [ slides ] : [] } ),
    ] } );
  },

  async onSlides( item ) {
    let reply;
    try {
      reply = await Api.request( "/api/sp/pptx?" + this.query( { drive_id: item.drive_id , item_id: item.item_id , account: item.account } ) );
    } catch ( error ) {
      App.showError( error.message );
      return;
    }
    const lines = [];
    const nodes = reply.slides.map( ( slide ) => {
      const heading = I18n.get( "sharepoint.slide_number" ).replace( "{number}" , () => String( slide.number ) );
      lines.push( heading , ...slide.paragraphs , "" );
      return Dom.el( "div" , { class: "mb-3" , children: [
        Dom.el( "h4" , { class: "h6" , text: heading } ),
        ...slide.paragraphs.map( ( paragraph ) => Dom.el( "p" , { class: "mb-1 text-break" , text: paragraph } ) ),
      ] } );
    } );
    if ( !reply.slides.some( ( slide ) => slide.paragraphs.length > 0 ) ) {
      nodes.length = 0;
      nodes.push( Dom.el( "p" , { class: "text-body-secondary mb-0" , text: I18n.get( "sharepoint.slides_empty" ) } ) );
    }
    this.slideText = lines.join( "\n" ).trim();
    Dom.text( Dom.get( "sp-slides-heading" ) , I18n.get( "sharepoint.slides_heading" ).replace( "{name}" , () => reply.name || item.name ) );
    Dom.swap( Dom.get( "sp-slides-body" ) , ...nodes );
    Dom.show( Dom.get( "sp-slides-card" ) , true );
    Dom.reveal( Dom.get( "sp-slides-card" ) );
  },

  // The clipboard where the browser allows it, and the text selected where it
  // does not (plain http), so Ctrl+C finishes the job.
  async onCopySlides() {
    try {
      await navigator.clipboard.writeText( this.slideText );
      Dom.toast( I18n.get( "ui.copied" ) , "ok" );
    } catch ( error ) {
      const range = document.createRange();
      range.selectNodeContents( Dom.get( "sp-slides-body" ) );
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange( range );
      Dom.toast( I18n.get( "ui.copy_hint" ) , "ok" );
    }
  },

  // Shows the curl command for the listing the form describes, and copies it.
  async onCurl() {
    const params = this.params();
    if ( params.target === "" ) {
      Dom.toast( I18n.get( "sharepoint.no_target" ) , "error" );
      return;
    }
    const url = window.location.origin + "/api/sp/items?" + this.query( params );
    const field = Dom.get( "sp-curl" );
    field.value = I18n.get( "sharepoint.curl_template" ).replace( "{url}" , () => url );
    Dom.show( field , true );
    try {
      await navigator.clipboard.writeText( field.value );
      Dom.toast( I18n.get( "ui.copied" ) , "ok" );
    } catch ( error ) {
      field.select();
      Dom.toast( I18n.get( "ui.copy_hint" ) , "ok" );
    }
  },
};
